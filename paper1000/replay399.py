"""Frozen 14-day relative-strength experiment. Offline candle inputs only."""
import json
import sys
import time
from statistics import fmean, pstdev

from replay398 import DAY, HOUR, Policy, archive, january, load, prepare, simulate


def regime(btc,t):
    prior = [btc[x].close for x in range(t-30*DAY,t,HOUR) if x in btc]
    return t in btc and len(prior)>=684 and btc[t].close>fmean(prior)


def width(series,t):
    returns = [series[x].close/series[x-HOUR].close-1
               for x in range(t-14*DAY+HOUR,t+1,HOUR)
               if x in series and x-HOUR in series]
    if len(returns)>=302:
        return min(.12,max(.04,3*pstdev(returns)*24**.5))


class Trail(Policy):
    def __init__(self,widths):
        self.widths = widths

    def exit_due(self,p,t,bid):
        if not p["entered"]:
            return True
        p["peak"] = max(p.get("peak",p["entry"]),bid)
        return t>=p["target"] or bid<=p["peak"]*(1-self.widths[p["entered"]])


def compare(data,steps,begin=None):
    hours = data[3]
    events = [(t,s) for t,s in prepare(data) if "strength" in s]
    allowed = {t for t,_ in events if regime(hours["BTC"],t)}
    widths = {t:width(hours[s["strength"]],t) for t,s in events}
    results = []
    for name,gate,trail in (("baseline",False,False),("regime",True,False),
                            ("trail",False,True),("combined",True,True)):
        selected = [(t,s) for t,s in events if (not gate or t in allowed)
                    and (not trail or widths[t] is not None)]
        for step in steps:
            policy = Trail({t+step:widths[t] for t,_ in selected}) if trail else Policy
            for spread in (5,10):
                row = simulate(data,selected,"strength_14",spread,step,begin=begin,policy=policy)
                results.append(dict(variant=name,**row))
    return results


def forward(data,now):
    start,end,minutes,hours = data
    first = january(2027)
    if now<january(2028) or start!=first-31*DAY or end!=january(2028):
        raise ValueError("Require December 2026 warmup and completed calendar 2027")
    for k in ("BTC","ETH"):
        if len(minutes[k])<.95*((end-start)//60) or len(hours[k])<.90*((end-start)//HOUR):
            raise ValueError("Insufficient coverage")
    return compare(data,[HOUR,60],begin=first)


def historical(old,new):
    if old[1]>new[0] or new[1]>january(2027):
        raise ValueError("Overlapping samples")
    return dict(earlier=compare(old,[HOUR]),recent=compare(new,[HOUR,60]))


if __name__=="__main__":
    if sys.argv[1]=="--forward":
        if time.time()<january(2028):
            raise SystemExit("Calendar 2027 is incomplete")
        result = forward(load(sys.argv[2]),time.time())
    else:
        result = historical(archive(sys.argv[1]),load(sys.argv[2]))
    print(json.dumps(result,indent=2))
