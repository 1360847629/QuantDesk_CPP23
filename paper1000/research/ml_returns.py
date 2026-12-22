"""Offline return forecasting; no trading or production access."""
import json,sys
from pathlib import Path
import numpy as np
from xgboost import XGBRegressor
from lightgbm import LGBMRegressor
from research import v3
from research.transformer_returns import TransformerRegressor
import simulator as sim

def samples(data):
    rows=[]
    for asset,series in data.items():
        for t in sorted(series):
            if t%300: continue
            keys=range(t-240*60,t+60,60)
            if any(k not in series for k in keys) or any(k not in series for k in range(t+60,t+31*60,60)): continue
            p=np.array([series[k] for k in keys])
            r=np.diff(np.log(p))
            x=[float(asset=="BTC")]
            for w in (5,15,30,60,120,240):
                x.extend([np.log(p[-1]/p[-1-w]),np.std(r[-w:]),p[-1]/np.mean(p[-w:])-1])
            # Features end at t; hypothetical execution at t+1 minute.
            y=np.log(series[t+30*60]/series[t+60])
            rows.append((t,x,y))
    return sorted(rows,key=lambda z:z[0])

def main():
    p=Path(sys.argv[1])
    rows=samples({a:v3.load(p/(a+".json")) for a in sim.ASSETS})
    start,end=rows[0][0],rows[-1][0]
    dev=start+.7*(end-start)
    cut=start+.5*(end-start)
    train=[r for r in rows if r[0]+1800<cut]
    val=[r for r in rows if cut<=r[0] and r[0]+1800<dev]
    X=np.array([r[1] for r in train]); y=np.array([r[2] for r in train])
    V=np.array([r[1] for r in val]); actual=np.array([r[2] for r in val])
    cost=np.log((1+sim.FEE)*(1+sim.SLIP)/((1-sim.FEE)*(1-sim.SLIP)))
    result={"train":len(train),"validation":len(val),"models":{}}
    predictions=[]
    for name,model in [("xgboost",XGBRegressor(n_estimators=150,max_depth=3,learning_rate=.03,n_jobs=2,random_state=42)),("lightgbm",LGBMRegressor(n_estimators=150,num_leaves=15,learning_rate=.03,n_jobs=2,random_state=42,verbosity=-1)),("transformer",TransformerRegressor())]:
        model.fit(X,y)
        pred=model.predict(V)
        predictions.append(pred)
        d={"mae":float(np.mean(abs(pred-actual))),"zero_forecast_mae":float(np.mean(abs(actual)))}
        for m in (1,2):
            selected=actual[pred>m*cost]-m*cost
            d[str(m)]={"signals":len(selected),"mean_net_log_return":float(selected.mean()) if len(selected) else None,"positive_fraction":float((selected>0).mean()) if len(selected) else None}
        result["models"][name]=d
    pred=np.mean(predictions,axis=0)
    d={"mae":float(np.mean(abs(pred-actual))),"zero_forecast_mae":float(np.mean(abs(actual)))}
    for m in (1,2):
        selected=actual[pred>m*cost]-m*cost
        d[str(m)]={"signals":len(selected),"mean_net_log_return":float(selected.mean()) if len(selected) else None,"positive_fraction":float((selected>0).mean()) if len(selected) else None}
    result["models"]["ensemble"]=d
    # Reweight only from outcomes whose 30-minute labels have matured.
    timestamps=np.array([r[0] for r in val])
    P=np.column_stack(predictions)
    adaptive=np.zeros(len(val))
    eligible=np.zeros(len(val),dtype=bool)
    for i,t in enumerate(timestamps):
        lo=np.searchsorted(timestamps,t-7*86400)
        hi=np.searchsorted(timestamps,t-1800,side="left")
        if hi-lo<200: continue
        hist=P[lo:hi]; realized=actual[lo:hi]
        for_cost=hist>cost
        counts=for_cost.sum(0)
        edges=np.divide((for_cost*(realized[:,None]-cost)).sum(0),np.maximum(counts,1))
        weights=np.where((counts>=20)&(edges>0),edges,0.)
        if weights.sum()>0:
            adaptive[i]=P[i]@ (weights/weights.sum())
            eligible[i]=True
    d={"eligible_observations":int(eligible.sum()),"mae":float(np.mean(abs(adaptive-actual)))}
    for m in (1,2):
        selected=actual[eligible & (adaptive>m*cost)]-m*cost
        d[str(m)]={"signals":len(selected),"mean_net_log_return":float(selected.mean()) if len(selected) else None,"positive_fraction":float((selected>0).mean()) if len(selected) else None}
    result["models"]["adaptive_ensemble"]=d
    print(json.dumps(result,indent=2,allow_nan=False))
if __name__=="__main__": main()
