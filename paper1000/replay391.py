"""Offline BTC/ETH replay. Usage: python replay391.py /path/to/coinbase.zip [--days 240]"""
import argparse
import collections
import json
import zipfile
import runtime39 as r
import crypto391


def run(path, days=None, spread=0):
    with zipfile.ZipFile(path) as z:
        m=json.loads(z.read("manifest.json"))
        start,end=m["start"],m["end_exclusive"]
        if days:
            end=min(end,start+days*86400)
        data={k:r.simulator.traded_closes(json.loads(z.read(k+".json")),end) for k in r.CRYPTO}
    s=dict(cash=100000,initial=100000,positions={},seen={},losses=dict.fromkeys(r.MODELS,0),
           baseline=100000,day="",fills=0,stopped=[],halt=False,cooldown={})
    totals=collections.Counter()
    def record(t,k,side,key,f):
        totals["fees"]+=f["fee_cents"]
        if side=="sell":
            totals["closed"]+=1
            totals["wins"]+=int(f["realized_cents"]>0)
            totals[key]+=f["realized_cents"]
            totals[k]+=f["realized_cents"]
    peak=100000
    hist={k:collections.deque(maxlen=crypto391.WINDOW) for k in data}
    for t in range(start+60,end+1,60):
        # Label orders by decision time. Fill at the following minute close.
        decision=t-60
        frames={}
        for k,d in data.items():
            if t not in d:
                hist[k].clear()
                continue
            if decision%900==0 or k in s["positions"]:
                bars=list(hist[k]) if decision%900==0 else []
                frames[k]=(bars if len(set(bars[-5:]))>1 else [],
                           d[t]*(1-spread/20000),d[t]*(1+spread/20000))
            hist[k].append(d[t])
        if frames or r.day(decision)!=s["day"]:
            r.tick(s,decision,frames,record)
            eq=r.equity(s)
            peak=max(peak,eq)
            totals["drawdown"]=max(totals["drawdown"],peak-eq)
        if t==start+240*86400:
            print("Day 240 equity in cents",r.equity(s),flush=True)
    print("Final equity in cents",r.equity(s),"open positions",len(s["positions"]),dict(totals))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("path")
    p.add_argument("--days",type=int)
    p.add_argument("--spread",type=float,default=0,help="Full spread in basis points")
    run(**vars(p.parse_args()))
