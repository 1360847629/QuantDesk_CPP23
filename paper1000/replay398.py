"""Cash-only BTC/ETH rotation and ratio reversion. Offline public candles only."""
import json
import math
import sys
from datetime import datetime, timezone
from statistics import fmean, pstdev

import runtime39 as engine
from replay395 import archive, load, HOUR
from replay396 import metrics, DAY

RULES = {f"{name}_{days}": (name, days) for name in ("strength","ratio") for days in (7,14)}


def choose(hours,t):
    """Daily close signal. Exclude the decision hour from ratio calibration."""
    def pair(x):
        return [hours[k][x].close for k in ("BTC","ETH")]

    if any(t not in hours[k] or t-14*DAY not in hours[k] for k in engine.CRYPTO):
        return {}
    now = pair(t)
    returns = [a/b-1 for a,b in zip(now,pair(t-14*DAY))]
    result = {}
    if max(returns) >= .02 and abs(returns[0]-returns[1]) >= .01:
        result["strength"] = "BTC" if returns[0]>returns[1] else "ETH"
    history = [math.log(a/b) for x in range(t-30*DAY,t,HOUR)
               if all(x in hours[k] for k in engine.CRYPTO) for a,b in [pair(x)]]
    if len(history)>=684 and (sd:=pstdev(history))>0:
        z = (math.log(now[0]/now[1])-fmean(history))/sd
        if abs(z)>=2:
            result["ratio"] = "BTC" if z<0 else "ETH"
    return result


def prepare(data):
    start,end,_,hours = data
    return [(t,choose(hours,t)) for t in range((start//DAY+31)*DAY,end,DAY)]


class Policy:
    @staticmethod
    def entry(intent,t,bid,ask,budget):
        if intent and budget>=500:
            name,days = RULES[intent]
            return ("momentum" if name=="strength" else "mean_reversion",t+days*DAY)

    @staticmethod
    def exit_due(p,t,bid):
        return bid<=.9*p["entry"] or t>=p["target"] or p["entered"]==0


def simulate(data,events,rule,spread=5,step=HOUR,cut=None,begin=None,*,policy=Policy,observe=None):
    start,end,minutes,hours = data
    if step not in (HOUR,60) or spread not in (5,10):
        raise ValueError("Invalid grid or spread")
    if cut is not None:
        end = min(cut,end)
    start = max(start,begin or start)
    state = dict(cash=100000,initial=100000,positions={},seen={},losses=dict.fromkeys(engine.MODELS,0),
                 baseline=100000,day="",fills=0,stopped=[],halt=False,cooldown={})
    gains,marks = [],{}
    fees = dd = missing = skipped = last = 0
    peak = 100000

    def record(t,k,side,key,f):
        nonlocal last,fees
        fees += f["fee_cents"]
        if side=="sell":
            last=t
            gains.append(f["realized_cents"])

    for t,signals in events:
        if t<start or t<=last or t>=end:
            continue
        strategy = rule.get(datetime.fromtimestamp(t,timezone.utc).year) if isinstance(rule,dict) else rule
        if strategy is None:
            continue
        name,days = RULES[strategy]
        k = signals.get(name)
        fill = t+step
        if not k or fill+days*DAY>=end:
            continue
        for stamp in range(fill,end,step):
            if step==HOUR:
                bar = hours[k].get(stamp)
                px = bar.close if bar else None
            else:
                px = minutes[k].get(stamp)
            if px is None:
                if stamp==fill:
                    skipped += 1
                    break
                missing += 1
                continue
            frame = (strategy if stamp==fill else None,px*(1-spread/20000),px*(1+spread/20000))
            engine.tick(state,stamp,{k:frame},record,policy)
            value = engine.equity(state)
            marks[(stamp-1)//DAY] = value
            peak = max(peak,value)
            dd = max(dd,peak-value)
            if not state["positions"]:
                break
        if state["positions"]:
            raise ValueError("Missing exit")
    net = state["cash"]-100000
    if observe is not None:
        observe(start,end,marks)
    losses = -sum(min(v,0) for v in gains)
    if net!=sum(gains) or losses!=sum(state["losses"].values()):
        raise ValueError("Ledger mismatch")
    return dict(rule=rule,minutes=step//60,spread=spread,net=net,closed=len(gains),fees=fees,
                gross_loss=losses,drawdown=dd,sharpe=metrics(start,end,marks),
                profit_factor=round(1+net/losses,3) if losses else None,
                without_best=net-max([0]+gains),missed_entries=skipped,missing_marks=missing)


def select(training):
    scores = {r["rule"]:r["without_best"] for r in training
              if r["closed"]>=10 and r["without_best"]>0}
    return max(scores,key=scores.get,default=None)


def january(year):
    return int(datetime(year,1,1,tzinfo=timezone.utc).timestamp())


def study(old,new):
    if old[1]>new[0]:
        raise ValueError("Overlapping periods")
    a,b = prepare(old),prepare(new)
    screen = {}
    for year in (2024,2025,"recent"):
        cut = old[1] if year=="recent" else january(year)
        training = [simulate(old,a,r,10,cut=cut) for r in RULES]
        screen[year] = dict(selected=select(training),training=training)
    plan = {y:screen[y]["selected"] for y in (2024,2025)}
    chosen = screen["recent"]["selected"]
    return dict(screen=screen,
                walk=[simulate(old,a,plan,s,begin=january(2024)) for s in (5,10)],
                frozen=[simulate(new,b,chosen,s,step) for step in (HOUR,60) for s in (5,10)],
                earlier=[simulate(old,a,r,s) for r in RULES for s in (5,10)],
                recent=[simulate(new,b,r,s,step) for r in RULES for step in (HOUR,60) for s in (5,10)])


if __name__=="__main__":
    print(json.dumps(study(archive(sys.argv[1]),load(sys.argv[2])),indent=2))
