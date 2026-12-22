"""Development-only rolling strategy selection; independent historical fold accounts."""
import json,sys
from pathlib import Path
import simulator as sim
from research import v3,portfolio

def main():
    p=Path(sys.argv[1])
    data={a:v3.load(p/(a+".json")) for a in sim.ASSETS}
    common=sorted(set.intersection(*(set(data[a]) for a in sim.ASSETS)))
    start=common[0]+14400
    end=common[0]+.7*(common[-1]-common[0])
    day=86400
    folds=[]
    for cut in range(start+21*day,int(end)-7*day+1,7*day):
        train=[t for t in common if cut-21*day<=t<cut]
        test=[t for t in common if cut<=t<cut+7*day]
        if len(train)<.95*21*1440 or len(test)<.95*7*1440: continue
        scores={mode:{str(m):portfolio.replay(data,train,mode,m) for m in (1,2)} for mode in ("cash","trend","reversion")}
        # Select on worst cost scenario; cash wins ties.
        selected=max(scores,key=lambda mode:min(x["pnl"] for x in scores[mode].values()))
        folds.append({"start":cut,"end":cut+7*day,"selected":selected,"training":scores,
                      "test":{str(m):portfolio.replay(data,test,selected,m) for m in (1,2)}})
    print(json.dumps({"folds":folds,"independent_fold_pnl_sum":{str(m):sum(f["test"][str(m)]["pnl"] for f in folds) for m in (1,2)}},indent=2,allow_nan=False))
if __name__=="__main__": main()
