"""Offline-only paper research. Run from paper1000 with python -m research.v3."""
import argparse
import json
from contextlib import closing
from statistics import mean, pstdev
from unittest.mock import patch

import simulator as sim
import v2


def decide(prices, state, asset, t, cost):
    """Use the 21 closes strictly before the simulated execution minute."""
    history, last = prices[:-1], prices[-1]
    center = mean(history)
    vol = v2.forecast(prices)
    plan = {"budget": max(0, min(150, state["equity"]*.15, .15/max(vol,1e-9), state.get("cash", state["equity"]))) }
    position = state["positions"].get(asset)
    if position:
        # Risk and time exits take priority over the target.
        move = last*position["qty"]/position["cost"]-1
        exit_now = (move <= -.006 or vol >= .004 or
                    t-position["entered"] >= 45*60)
        if position["strategy"] == "reversion":
            exit_now |= last >= center or move >= 1.5*cost
        else:
            exit_now |= last < mean(history[-8:]) or move >= 2*cost
        return ("sell" if exit_now else "hold"), plan

    if (state["stop"] or vol >= .004 or
            t-state.get("last_exit",{}).get(asset,-1800) < 1800):
        return "hold", plan

    # Require a rebound after a dip or a second close above the breakout.
    # Movement is a screening condition only, never a predicted return.
    previous = history[-1]
    path = sum(abs(b-a) for a,b in zip(history[:-1],history[1:-1]))
    efficiency = abs(history[-2]-history[0])/path if path else 0
    downtrend = efficiency >= .32 and history[-2] < history[0]
    threshold = max(cost*1.25, 2*vol)
    if (not downtrend and previous < center-2*pstdev(history) and previous < last
            and center/last-1 > threshold and last/previous-1 >= .5*vol):
        return "reversion", plan
    if (efficiency >= .32 and last > previous > max(history[:-1]) and
            last/prices[-16]-1 > threshold and
            mean(history[-5:]) > mean(history[-15:]) and
            last/previous-1 <= max(2*vol,.001)):
        return "momentum", plan
    return "hold", plan


def load(path):
    with open(path, encoding="utf8") as f:
        rows = json.load(f)
    if not rows or len({r[0] for r in rows}) != len(rows):
        raise ValueError("Empty or duplicate bars")
    return sim.traded_closes(rows,max(r[0] for r in rows))


def replay(data, times, multiplier=1):
    # Independent, disposable accounts only. Overrides restored after each run.
    with closing(sim.ledger(":memory:")) as a, closing(sim.ledger(":memory:")) as b, \
            closing(sim.ledger(":memory:")) as c, \
            patch.object(sim,"FEE",sim.FEE*multiplier), patch.object(sim,"SLIP",sim.SLIP*multiplier):
        cost = (1+sim.FEE)*(1+sim.SLIP)/((1-sim.FEE)*(1-sim.SLIP))-1
        for t in times:
            window = range(t-21*60,t+1,60)
            bars = {x:{k:data[x][k] for k in window} for x in sim.ASSETS}
            sim.process(a,bars,t,replay=True,shadow=b)
            state = sim.read(c)
            decisions = {x:decide(list(bars[x].values())[:-1],state,x,t,cost)
                         for x in sim.ASSETS}
            sim.step(c,t,{x:bars[x][t] for x in sim.ASSETS},
                     {x:d[0] for x,d in decisions.items()},
                     {x:d[1] for x,d in decisions.items()})
        results = {}
        for label,db in zip(("V1","V2","V3"),(a,b,c)):
            s = sim.read(db)
            results[label] = dict(pnl=s["pnl"],fees=s["fees"],fills=s["fills"],
                                  open_positions=list(s["positions"]),stop=s["stop"],
                                  **v2.metrics(s))
        return results


def compare(data):
    times = sorted(set.intersection(*(set(data[a]) for a in sim.ASSETS)))
    if len(times)<120 or any(y-x!=60 for x,y in zip(times,times[1:])):
        raise ValueError("Need at least 120 consecutive synchronized minute closes")
    runs = {}
    for name,start,end,factor in [
            ("full",21,len(times),1), ("double_cost",21,len(times),2),
            ("block_3",len(times)//2,3*len(times)//4,1),
            ("block_4",3*len(times)//4,len(times),1)]:
        sample = times[start:end]
        runs[name] = dict(first=sample[0],last=sample[-1],minutes=len(sample),
                          results=replay(data,sample,factor))
    return runs


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("btc")
    parser.add_argument("eth")
    args = parser.parse_args()
    print(json.dumps(compare({"BTC":load(args.btc),"ETH":load(args.eth)}),indent=2,allow_nan=False))
