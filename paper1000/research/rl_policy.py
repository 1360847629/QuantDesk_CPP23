"""Offline single-asset fixed-notional research; not a production allocator."""
import json,sys,math
from pathlib import Path
from collections import defaultdict
import numpy as np
from research import v3
import simulator as sim

def episodes(series):
    rows=[]
    for t in sorted(series):
        if t%1800: continue
        if any(k not in series for k in range(t-14400,t+1801,60)): continue
        p=series[t]
        trend=p/series[t-3600]-1
        long=p/series[t-14400]-1
        vol=np.std([math.log(series[k]/series[k-60]) for k in range(t-3600+60,t+60,60)])
        state=(int(np.digitize(trend,[-.003,.003])),int(np.digitize(long,[-.008,.008])),int(vol>.001))
        rows.append((t,state,series[t+1800]/series[t+60]-1))
    return rows

def main():
    rng=np.random.default_rng(42)
    cost=(1+sim.FEE)*(1+sim.SLIP)/((1-sim.FEE)*(1-sim.SLIP))-1
    result={}
    for a in sim.ASSETS:
        rows=episodes(v3.load(Path(sys.argv[1])/(a+".json")))
        start,end=rows[0][0],rows[-1][0]
        cut=start+.5*(end-start); dev=start+.7*(end-start)
        train=[r for r in rows if r[0]+1800<cut]
        val=[r for r in rows if cut<=r[0] and r[0]+1800<dev]
        q=defaultdict(lambda:np.zeros(2))
        for epoch in range(30):
            for _,s,r in train:
                action=int(rng.integers(2)) if rng.random()<.2 else int(np.argmax(q[s]))
                net=action*(r-cost)
                reward=net-.5*max(0,-net)
                q[s][action]+=.05*(reward-q[s][action])
        out={}
        for m in (1,2):
            pnl=0.; peak=0.; dd=0.; trades=0; wins=0
            for _,s,r in val:
                if pnl<=-25: break
                if q[s][1]<=q[s][0]+(m-1)*cost: continue
                net=25*(r-m*cost)
                pnl+=net; trades+=1; wins+=net>0
                peak=max(peak,pnl); dd=max(dd,peak-pnl)
            out[str(m)]={"pnl":pnl,"trades":trades,"wins":wins,"drawdown_dollars":dd,"cash_benchmark":0}
        result[a]={"train":len(train),"validation":len(val),"results":out}
    print(json.dumps(result,indent=2))
if __name__=="__main__": main()
