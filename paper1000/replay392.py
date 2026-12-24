"""Run offline from paper1000 with python replay392.py /path/to/history.zip."""
import argparse
import json
import zipfile
from collections import Counter
import runtime39 as r
from crypto392 import DAY, RULES, Policy, pick, select


def load(path):
    with zipfile.ZipFile(path) as z:
        meta=json.loads(z.read("manifest.json"))
        start,end=meta["start"],meta["end_exclusive"]
        if meta["granularity"]!=60 or start%60 or end%60 or end-start<=90*DAY:
            raise ValueError("Need aligned minute bars and more than 90 days")
        data={}
        for k in r.CRYPTO:
            rows=json.loads(z.read(k+".json"))
            if any(a[0]>=b[0] for a,b in zip(rows,rows[1:])):
                raise ValueError("Out-of-order or duplicate candles")
            data[k]=r.simulator.traded_closes(rows,end)
    return start,end,data


def hourly(data,t):
    if t%3600:
        return {}
    return {k:[d.get(j,0) for j in range(t-72*3600,t+1,3600)] for k,d in data.items()}


def schedule(events,start,end):
    result={}
    for t in range(start+90*DAY,end,30*DAY):
        result[t]=select({k:[p for ts,p in series if t-90*DAY<=ts<t]
                          for k,series in events.items()})
    return result


def simulate(dataset,spread,plan):
    start,end,data=dataset
    s=dict(cash=100000,initial=100000,positions={},seen={},losses=dict.fromkeys(r.MODELS,0),
           baseline=100000,day="",fills=0,stopped=[],halt=False,cooldown={})
    trades=[]
    totals=Counter()
    peak=100000
    rule=None
    blocks=[]
    last=peak

    def record(t,k,side,key,f):
        totals["fees"]+=f["fee_cents"]
        if side=="sell":
            pnl=f["realized_cents"]
            trades.append((t,pnl))
            totals["wins"]+=int(pnl>0)
            totals[k]+=pnl

    # Select with completed hourly closes. Use the next minute close as a
    # quote proxy, then run the shared execution and loss checks at that quote.
    for t in range(start+60,end+1,60):
        decision=t-60
        if decision in plan:
            if decision>start+90*DAY:
                blocks.append(r.equity(s)-last)
            last=r.equity(s)
            rule=plan[decision]
        candidate=None
        if rule and decision%3600==0 and not s["positions"] and end-t>(7 if rule=="weekly" else 2)*DAY:
            if rule=="weekly":
                # Monday at 00:00 UTC, using the preceding 28 daily intervals.
                if (decision//DAY+3)%7==0 and decision%DAY==0:
                    daily={k:[d.get(j,0) for j in range(decision-28*DAY,decision+1,DAY)]
                           for k,d in data.items()}
                    candidate=pick(daily,rule)
            else:
                candidate=pick(hourly(data,decision),rule)
        if not candidate and not s["positions"] and t%DAY:
            continue
        frames={}
        for k,d in data.items():
            if t not in d or (k!=candidate and k not in s["positions"]):
                continue
            intent=(rule,d[decision]) if k==candidate else None
            frames[k]=(intent,d[t]*(1-spread/20000),d[t]*(1+spread/20000))
        r.tick(s,t,frames,record,Policy)
        if rule=="weekly" and candidate in s["positions"]:
            s["positions"][candidate]["weekly"]=True
        eq=r.equity(s)
        peak=max(peak,eq)
        totals["drawdown"]=max(totals["drawdown"],peak-eq)
    if s["positions"]:
        raise ValueError("Incomplete final liquidation")
    if s["cash"]-100000!=sum(p for _,p in trades):
        raise ValueError("Ledger discrepancy")
    blocks.append(s["cash"]-last)
    return trades,dict(totals,net=s["cash"]-100000,closed=len(trades),blocks=blocks)


def run(dataset,spread):
    start,end,_=dataset
    events={}
    report={}
    for key in RULES:
        events[key],stats=simulate(dataset,spread,{start:key})
        stats.pop("blocks")
        report[key]=stats
    plan=schedule(events,start,end)
    _,stats=simulate(dataset,spread,plan)
    return dict(spread_bps=spread,controls=report,plan=list(plan.values()),adaptive=stats)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path")
    data=load(parser.parse_args().path)
    for bps in (0,5,10):
        print(json.dumps(run(data,bps)),flush=True)
