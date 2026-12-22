"""Offline candidate; no production activation."""
from statistics import mean, pstdev
from contextlib import closing
from unittest.mock import patch
import simulator as sim
import v2
from research import v3, regime_hmm

def regime(prices):
    returns=[b/a-1 for a,b in zip(prices[:-1],prices[1:])]
    variance=returns[0]**2
    for x in returns[1:]:
        variance=.94*variance+.06*x*x
    path=sum(abs(x) for x in returns)
    efficiency=sum(returns)/path if path else 0
    return efficiency, variance**.5

def garch_forecast(prices):
    # Fixed stationary GARCH(1,1) research parameters, not fitted.
    returns=[b/a-1 for a,b in zip(prices[:-1],prices[1:])]
    seed=returns[:30]
    base=max(1e-12,sum(x*x for x in seed)/len(seed))
    variance=base
    for x in returns[30:]:
        variance=.03*base+.10*x*x+.87*variance
    return variance**.5

def decide(prices,state,asset,t,cost,use_hmm=False,use_garch=False):
    last=prices[-1]
    fast=mean(prices[-15:])
    slow=mean(prices[-60:])
    long=mean(prices[-240:])
    vol=pstdev([b/a-1 for a,b in zip(prices[-61:-1],prices[-60:])])
    plan={"budget":25}
    p=state["positions"].get(asset)
    if p:
        move=last*p["qty"]/p["cost"]-1
        exit_now=move<=-.008 or t-p["entered"]>=240*60 or (move>=cost and last<fast) or fast<slow
        return ("sell" if exit_now else "hold"),plan
    if state["stop"] or t-state.get("last_exit",{}).get(asset,-14400)<14400:
        return "hold",plan
    # Only enter sustained trends with a pullback and recovery.
    efficiency, forecast=regime(prices)
    if use_garch:
        forecast=garch_forecast(prices)
    hurdle=max(3*cost,forecast*12,vol*8)
    if efficiency<.12 or forecast>.003:
        return "hold",plan
    if fast>slow>long and last>fast and prices[-2]<=fast and last/prices[-240]-1>hurdle:
        if use_hmm:
            bear,side,bull=regime_hmm.probabilities(prices[-120:])
            if bull<.55 or bear>.2:
                return "hold",plan
        return "momentum",plan
    return "hold",plan

def replay(data,times,multiplier=1,use_hmm=False,use_garch=False):
    with closing(sim.ledger(":memory:")) as db, patch.object(sim,"FEE",sim.FEE*multiplier), patch.object(sim,"SLIP",sim.SLIP*multiplier):
        cost=(1+sim.FEE)*(1+sim.SLIP)/((1-sim.FEE)*(1-sim.SLIP))-1
        for t in times:
            marks={a:data[a][t] for a in sim.ASSETS}
            state=sim.read(db)
            window=range(t-240*60,t,60)
            if any(k not in data[a] for a in sim.ASSETS for k in window):
                signals={a:"sell" if a in state["positions"] else "hold" for a in sim.ASSETS}
                sim.step(db,t,marks,signals)
                continue
            d={a:decide([data[a][k] for k in window],state,a,t,cost,use_hmm,use_garch) for a in sim.ASSETS}
            sim.step(db,t,marks,{a:x[0] for a,x in d.items()},{a:x[1] for a,x in d.items()})
        s=sim.read(db)
        return dict(pnl=s["pnl"],fees=s["fees"],fills=s["fills"],stop=s["stop"],open_positions=list(s["positions"]),**v2.metrics(s))

if __name__=="__main__":
    import sys,json
    from pathlib import Path
    p=Path(sys.argv[1])
    data={a:v3.load(p/(a+".json")) for a in sim.ASSETS}
    common=sorted(set.intersection(*(set(data[a]) for a in sim.ASSETS)))
    split=common[0]+int((common[-1]-common[0])*.7)
    times=[t for t in common[240:] if t<split]
    print(json.dumps({"development":{name:{str(m):replay(data,times,m,h,g) for m in (1,2)} for name,h,g in (("baseline",False,False),("hmm",True,False),("garch",False,True),("hmm_garch",True,True))}},indent=2,allow_nan=False))
