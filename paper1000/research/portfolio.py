"""Development-only shared portfolio replay, no production access."""
import json,sys
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
from statistics import mean,pstdev
import simulator as sim
import v2
from research import v3,v31

def replay(data,times,mode,m):
    with closing(sim.ledger(":memory:")) as db, patch.object(sim,"FEE",sim.FEE*m), patch.object(sim,"SLIP",sim.SLIP*m):
        cost=(1+sim.FEE)*(1+sim.SLIP)/((1-sim.FEE)*(1-sim.SLIP))-1
        for t in times:
            state=sim.read(db)
            marks={a:data[a][t] for a in sim.ASSETS}
            signals={}; plans={}
            for a in sim.ASSETS:
                plans[a]={"budget":25}
                p=state["positions"].get(a)
                window=range(t-14400,t,60)
                if t==times[-1] or any(k not in data[a] for k in window):
                    signals[a]="sell" if p else "hold"
                    continue
                x=[data[a][k] for k in window]
                if mode=="trend":
                    signals[a],plans[a]=v31.decide(x,state,a,t,cost,True,True)
                    continue
                avg=mean(x[-60:]); sd=pstdev(x[-60:]); z=(x[-1]-avg)/max(sd,1e-12)
                if p:
                    move=x[-1]*p["qty"]/p["cost"]-1
                    signals[a]="sell" if z>=0 or move<-.008 or t-p["entered"]>=14400 else "hold"
                elif mode=="reversion" and not state["stop"] and t-state.get("last_exit",{}).get(a,-14400)>=14400 and z<-2 and avg/x[-1]-1>2*cost and abs(v31.regime(x)[0])<.12:
                    signals[a]="reversion"
                else:
                    signals[a]="hold"
            sim.step(db,t,marks,signals,plans)
        s=sim.read(db)
        return dict(pnl=s["pnl"],fees=s["fees"],fills=s["fills"],cash=s["cash"],stop=s["stop"],open_positions=list(s["positions"]),**v2.metrics(s))

def main():
    p=Path(sys.argv[1]); data={a:v3.load(p/(a+".json")) for a in sim.ASSETS}
    common=sorted(set.intersection(*(set(data[a]) for a in sim.ASSETS)))
    cut=common[0]+.7*(common[-1]-common[0])
    times=[t for t in common[240:] if t<cut]
    print(json.dumps({mode:{str(m):replay(data,times,mode,m) for m in (1,2)} for mode in ("cash","trend","reversion")},indent=2,allow_nan=False))
if __name__=="__main__": main()
