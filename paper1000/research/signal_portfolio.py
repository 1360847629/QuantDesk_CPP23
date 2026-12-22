"""Offline shared ledger for timestamped learned signals."""
import json,sys
from pathlib import Path
from collections import defaultdict
from contextlib import closing
from unittest.mock import patch
import numpy as np
import simulator as sim
import v2
from research import v3,rl_policy,ml_returns
from research.transformer_returns import TransformerRegressor
from xgboost import XGBRegressor
from lightgbm import LGBMRegressor

def replay(data,times,entries,m):
    with closing(sim.ledger(":memory:")) as db, patch.object(sim,"FEE",sim.FEE*m), patch.object(sim,"SLIP",sim.SLIP*m):
        for t in times:
            s=sim.read(db); signals={}
            for a in sim.ASSETS:
                p=s["positions"].get(a)
                if p:
                    signals[a]="sell" if t-p["entered"]>=29*60 or t==times[-1] else "hold"
                else:
                    signals[a]="momentum" if (a,t) in entries and t!=times[-1] else "hold"
            sim.step(db,t,{a:data[a][t] for a in sim.ASSETS},signals,{a:{"budget":25} for a in sim.ASSETS})
        s=sim.read(db)
        return dict(pnl=s["pnl"],fees=s["fees"],fills=s["fills"],stop=s["stop"],open_positions=list(s["positions"]),**v2.metrics(s))

def main():
    p=Path(sys.argv[1]); data={a:v3.load(p/(a+".json")) for a in sim.ASSETS}
    common=sorted(set.intersection(*(set(data[a]) for a in sim.ASSETS)))
    start,end=common[0]+14400,common[-1]-1800
    cut=start+.5*(end-start); dev=start+.7*(end-start)
    times=[t for t in common if cut<=t<dev]
    cost=np.log((1+sim.FEE)*(1+sim.SLIP)/((1-sim.FEE)*(1-sim.SLIP)))
    rng=np.random.default_rng(42); rl={1:set(),2:set()}
    for a in sim.ASSETS:
        rows=rl_policy.episodes(data[a]); q=defaultdict(lambda:np.zeros(2))
        train=[r for r in rows if r[0]+1800<cut]
        for _ in range(30):
            for _,s,r in train:
                action=int(rng.integers(2)) if rng.random()<.2 else int(np.argmax(q[s]))
                net=action*(r-np.expm1(cost))
                q[s][action]+=.05*(net-.5*max(0,-net)-q[s][action])
        for t,s,_ in rows:
            if cut<=t and t+1800<dev:
                for m in (1,2):
                    if q[s][1]>q[s][0]+(m-1)*np.expm1(cost): rl[m].add((a,t+60))
    rows=ml_returns.samples(data)
    train=[r for r in rows if r[0]+1800<cut]
    val=[r for r in rows if cut<=r[0] and r[0]+1800<dev]
    X=np.array([r[1] for r in train]); y=np.array([r[2] for r in train])
    V=np.array([r[1] for r in val]); actual=np.array([r[2] for r in val]); ts=np.array([r[0] for r in val])
    preds=[]
    for model in (XGBRegressor(n_estimators=150,max_depth=3,learning_rate=.03,n_jobs=2,random_state=42),LGBMRegressor(n_estimators=150,num_leaves=15,learning_rate=.03,n_jobs=2,random_state=42,verbosity=-1),TransformerRegressor()):
        model.fit(X,y); preds.append(model.predict(V))
    P=np.column_stack(preds); adaptive={1:set(),2:set()}
    for i,t in enumerate(ts):
        lo=np.searchsorted(ts,t-7*86400); hi=np.searchsorted(ts,t-1800,side="left")
        if hi-lo<200: continue
        mask=P[lo:hi]>cost; counts=mask.sum(0)
        edge=(mask*(actual[lo:hi,None]-cost)).sum(0)/np.maximum(counts,1)
        w=np.where((counts>=20)&(edge>0),edge,0.)
        if not w.sum(): continue
        pred=P[i]@(w/w.sum()); a="BTC" if V[i,0] else "ETH"
        for m in (1,2):
            if pred>m*cost: adaptive[m].add((a,int(t)+60))
    print(json.dumps({name:{str(m):replay(data,times,entries[m],m) for m in (1,2)} for name,entries in (("adaptive",adaptive),("rl",rl))},indent=2,allow_nan=False))
if __name__=="__main__": main()
