"""Time-ordered replay on saved Coinbase Exchange one-minute candles."""
import sys
import json
import math
from statistics import mean
import simulator as sim
import v2


def evaluate(data, start, end):
    a,b = sim.ledger(":memory:"),sim.ledger(":memory:")
    subset = {x:{t:p for t,p in bars.items() if start-1260<=t<=end}
              for x,bars in data.items()}
    sim.process(a,subset,end,True,b)
    result = {}
    for name,db in (("V1",a),("V2",b)):
        s = sim.read(db)
        result[name] = dict(pnl=s["pnl"],fees=s["fees"],fills=s["fills"],**v2.metrics(s))
        db.close()
    return result


def research(data, times):
    # Expanding-window online logistic regression. Score before learning each label.
    weights = [0.0]*4
    scores = []
    for i,t in enumerate(times):
        if i<21 or times[i-21]!=t-1260:
            continue
        batch = []
        for bars in data.values():
            past = [bars[k] for k in times[i-21:i]]
            vol = max(.0001,v2.forecast(past))
            x = [1]+[max(-3,min(3,(past[-1]/past[-1-n]-1)/vol/math.sqrt(n)))
                     for n in (1,5,15)]
            prob = 1/(1+math.exp(-sum(w*f for w,f in zip(weights,x))))
            y = int(bars[t]>past[-1])
            if i>=len(times)//2:
                scores.append((prob-y)**2)
            batch.append([(y-prob)*f for f in x])
        weights = [w+.01*mean(g) for w,g in zip(weights,zip(*batch))]
    return dict(brier=mean(scores) if scores else None, samples=len(scores),
                neutral_brier=.25)


if __name__=="__main__":
    data = {}
    for a,path in zip(sim.ASSETS,sys.argv[1:],strict=True):
        with open(path) as f:
            rows = json.load(f)
        data[a] = sim.traded_closes(rows,max(row[0] for row in rows))
    times = sorted(set.intersection(*(set(v) for v in data.values())))
    if len(times)<120:
        raise SystemExit("Need 120 or more shared bars")
    print("Full sample",evaluate(data,times[21],times[-1]))
    for j in range(2,4):
        lo,hi = times[len(times)*j//4],times[len(times)*(j+1)//4-1]
        print("Forward block",lo,hi,evaluate(data,lo,hi))
    print("Research only",research(data,times))
