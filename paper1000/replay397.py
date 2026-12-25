"""Offline BTC/ETH trend test. No database or broker access."""
import json
import sys
from datetime import datetime, timezone
from statistics import fmean

import runtime39 as engine
from replay395 import archive, load, HOUR
from replay396 import metrics, DAY


def setup(series, t, spread):
    bars = [series.get(t-i*HOUR) for i in range(72)]
    if any(b is None for b in bars[:25]):
        return
    valid = [b.close for b in bars if b]
    if len(valid)<66:
        return
    last = bars[0].close
    fast = fmean(b.close for b in bars[:24])
    momentum = last/bars[24].close-1
    if not last > fast > fmean(valid) or last <= max(b.high for b in bars[1:25]):
        return
    atr = fmean(max(b.high,p.close)-min(b.low,p.close)
                for b,p in zip(bars[:14],bars[1:15]))/last
    # Include a 20 bp buffer for two cents of rounding at roughly $10.
    cost = (30+spread+20)/10000
    if momentum <= 2*cost or 3*atr <= 2*cost:
        return
    return momentum, min(.05,max(.01,3*atr))


def signals(data, spread):
    start,end,_,hours = data
    out = []
    for t in range((start//HOUR+72)*HOUR,end,HOUR):
        choices = [(v[0],k,v[1]) for k in engine.CRYPTO
                   if (v:=setup(hours[k],t,spread))]
        if choices:
            _,k,stop = max(choices)
            out.append((t,k,stop))
    return out


class Trend:
    @staticmethod
    def entry(intent,t,bid,ask,budget):
        if intent and budget>=500:
            return "momentum",intent

    @staticmethod
    def exit_due(p,t,bid):
        p["high"] = max(p.get("high",p["entry"]),bid)
        return bid <= p["high"]*(1-p["target"]) or t-p["entered"] >= 3*DAY


def simulate(data, candidates, spread, step, end=None, enabled=None):
    start,limit,minutes,hours = data
    end = limit if end is None else min(limit,end)
    if step not in (60,300,HOUR) or spread not in (5,10):
        raise ValueError("invalid scenario")
    s = dict(cash=100000,initial=100000,positions={},seen={},losses=dict.fromkeys(engine.MODELS,0),
             baseline=100000, day="",fills=0,stopped=[],halt=False,cooldown={})
    marks, gains, years = {}, [], {}
    peak = 100000
    dd = fees = missing = skipped = last_exit = 0

    def record(t,k,side,key,f):
        nonlocal fees,last_exit
        fees += f["fee_cents"]
        if side=="sell":
            last_exit = t
            gain = f["realized_cents"]
            gains.append(gain)
            year = datetime.fromtimestamp(t,timezone.utc).year
            years[year] = years.get(year,0)+gain

    for decision,k,stop in candidates:
        fill = decision+step
        if decision<=last_exit or fill+3*DAY>=end:
            continue
        if enabled is not None and datetime.fromtimestamp(decision,timezone.utc).year not in enabled:
            continue
        for t in range(fill,end,step):
            if step==HOUR:
                bar = hours[k].get(t)
                px = bar.close if bar else None
            else:
                px = minutes[k].get(t)
            if px is None:
                if t==fill:
                    skipped += 1
                    break
                missing += 1
                continue
            q = (stop if t==fill else None, px*(1-spread/20000), px*(1+spread/20000))
            engine.tick(s,t,{k:q},record,Trend)
            value = engine.equity(s)
            marks[(t-1)//DAY] = value
            peak = max(peak,value)
            dd = max(dd,peak-value)
            if not s["positions"]:
                break
        if s["positions"]:
            raise ValueError("incomplete exit")
    net = s["cash"]-100000
    if net != sum(gains):
        raise ValueError("cash reconciliation failed")
    return dict(minutes=step//60,spread=spread,net=net,closed=len(gains),fees=fees,
                drawdown=dd,sharpe=metrics(start,end,marks),without_best=net-max([0]+gains),
                annual=years,missing_marks=missing,missed_entries=skipped,
                loss_stop=bool(s["stopped"]))


def eligible(r):
    return r["closed"]>=10 and r["without_best"]>0


def study(old,recent):
    if old[1]>recent[0]:
        raise ValueError("overlap")
    result = {}
    for label,data,steps in (("earlier",old,[HOUR]),("recent",recent,[HOUR,300,60])):
        rows = []
        for spread in (5,10):
            candidates = signals(data,spread)
            for step in steps:
                rows.append(simulate(data,candidates,spread,step))
        result[label] = rows
    prior = signals(old,10)
    screen = {}
    for year in (2024,2025,"recent"):
        cut = old[1] if year=="recent" else int(datetime(year,1,1,tzinfo=timezone.utc).timestamp())
        r = simulate(old,prior,10,HOUR,end=cut)
        screen[str(year)] = dict(training=r,eligible=eligible(r))
    selected = {y for y in (2024,2025) if screen[str(y)]["eligible"]}
    result["screen"] = screen
    result["walk_forward"] = dict(
        earlier=simulate(old,signals(old,5),5,HOUR,enabled=selected),
        recent=simulate(recent,signals(recent,5),5,HOUR,
                        enabled=None if screen["recent"]["eligible"] else set()))
    return result


if __name__=="__main__":
    print(json.dumps(study(archive(sys.argv[1]),load(sys.argv[2])),indent=2))
