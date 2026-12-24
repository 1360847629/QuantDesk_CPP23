"""Offline market breadth comparison. No connection to the paper worker."""
import argparse
import json
import math
import statistics
import zipfile

from replay394 import Bar, HOUR, decisions, load, replay


def breadth(hours, decision):
    """At least one asset must close at or above its trailing seven-day average."""
    if set(hours) != {"BTC","ETH"}:
        return None
    positive = 0
    for series in hours.values():
        if decision not in series:
            return None
        values = [series[t].close for t in range(decision-167*HOUR,decision+1,HOUR)
                  if t in series]
        if len(values)<160 or not all(0<v<math.inf for v in values):
            return None
        positive += values[-1] >= statistics.fmean(values)
    return positive > 0


def archive(path):
    with zipfile.ZipFile(path) as z:
        start,end,raw,windows = json.loads(z.read("history395.json"))
    hours,prices = {},{}
    for k in ("BTC","ETH"):
        hours[k],prices[k] = {},{}
        for source,step in ((raw[k],HOUR),(windows[k],300)):
            for key,row in source.items():
                t,lo,hi,op,cl,vol = row
                if not (int(key)==t and t%step==0 and start<=t<end
                        and 0<lo<=op<=hi<math.inf and lo<=cl<=hi and vol>0):
                    raise ValueError("Invalid Coinbase row")
                if step==HOUR:
                    hours[k][t+step]=Bar(op,lo,hi,cl,vol)
                else:
                    prices[k][t+step]=cl
    for k,d in hours.items():
        if len(d)<.95*((end-start)//HOUR):
            raise ValueError("Insufficient hourly coverage")
    for t,k in decisions((start,end,{},hours),0,True):
        if t+300 not in prices[k]:
            raise ValueError("Missing entry window")
        prices[k][t]=hours[k][t].close
    return start,end,prices,hours


def compare(dataset,delays,entries=None):
    candidates = list(decisions(dataset,0,True))
    selected = [x for x in candidates if breadth(dataset[3],x[0])]
    weak = [x for x in candidates if breadth(dataset[3],x[0]) is False]
    for delay in delays:
        # At five minutes use the same grid for entry and every subsequent exit.
        sample = dataset
        if delay==5 or entries is not None:
            grid = {k:{t:v for t,v in d.items() if t%300==0}
                    for k,d in dataset[2].items()}
            sample = dataset[0],dataset[1],grid,dataset[3]
        for spread in (5,10):
            for label,signals in (("original",candidates),("breadth",selected),("weak",weak)):
                result = replay(sample,signals,spread,delay,year_totals=True,
                                entry_prices=entries if delay==1 else None)
                result.pop("late")
                unobserved=sum(t+60 not in entries[k] for t,k in signals) if entries else 0
                yield dict(missing_entries=unobserved,exit_minutes=5 if entries is not None else delay,rule=label,signals=len(signals),**result)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path")
    parser.add_argument("--earlier",action="store_true")
    parser.add_argument("--entries",help="Earlier entry archive, or native to use recent minute entries with 5-minute exits")
    args=parser.parse_args()
    data=archive(args.path) if args.earlier else load(args.path)
    entries=None
    if args.entries:
        if args.earlier:
            with zipfile.ZipFile(args.entries) as z:
                raw=json.loads(z.read("entries395.json"))
            entries={k:{int(t):v for t,v in d.items()} for k,d in raw.items()}
        elif args.entries=="native":
            entries=data[2]
        else:
            parser.error("Use --entries native with recent history")
        required=list(decisions(data,0,True))
        missing=sum(t+60 not in entries[k] for t,k in required)
        if missing > len(required)*.05:
            raise ValueError("More than 5% of entry quotes missing")
        if any(not 0<v<math.inf for series in entries.values() for v in series.values()):
            raise ValueError("Invalid quote")
    for row in compare(data,[1] if entries else ([5] if args.earlier else [1,5]),entries):
        print(json.dumps(row),flush=True)
