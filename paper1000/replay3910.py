"""v3.9.10. Research-only cadence comparison with circular block resampling."""
import json
import random
import sys
import time
from math import sqrt

from replay398 import DAY, HOUR, archive, choose, january, load, simulate
from replay399 import regime, forward as frozen_forward


def schedule(data):
    start,end,_,hours = data
    first = (start//DAY+31)*DAY
    out = []
    for t in range(first,end,6*HOUR):
        if regime(hours["BTC"],t):
            signals = choose(hours,t)
            if "strength" in signals:
                out.append((t,signals))
    return out


def returns(start,end,marks):
    last = 100000
    for d in range(start//DAY,(end-1)//DAY+1):
        value = marks.get(d,last)
        if d*DAY>=start and (d+1)*DAY<=end:
            yield value/last-1
        last = value


def band(xs,block=28,reps=2000):
    """Resample consecutive daily returns. Include idle days and preserve length."""
    n = len(xs)
    if n<block or not any(xs):
        return None
    rng = random.Random(3910)
    sums = [0.]
    squares = [0.]
    for x in xs+xs[:block]:
        sums.append(sums[-1]+x)
        squares.append(squares[-1]+x*x)
    estimates = []
    for _ in range(reps):
        total = sq = 0.
        for offset in range(0,n,block):
            i = rng.randrange(n)
            j = i+min(block,n-offset)
            total += sums[j]-sums[i]
            sq += squares[j]-squares[i]
        variance = (sq-total**2/n)/(n-1)
        if variance>1e-24:
            estimates.append(total/n*sqrt(365/variance))
    estimates.sort()
    if len(estimates)<.95*reps:
        return None
    return [round(estimates[int(q*len(estimates))],3) for q in (.025,.975)]


def compare(data,steps,begin=None):
    events = schedule(data)
    rows = []
    for cadence in (24,6):
        selected = [(t,s) for t,s in events if t%(cadence*HOUR)==0]
        for days in (14,7):
            for step in steps:
                for spread in (5,10):
                    xs = []
                    def observe(start,end,marks):
                        xs.extend(returns(start,end,marks))
                    row = simulate(data,selected,f"strength_{days}",spread,step,
                                   begin=begin,observe=observe)
                    rows.append(dict(cadence_hours=cadence,hold_days=days,
                                     sharpe_band=band(xs),**row))
    return rows


def historical(old,new):
    if old[1]>new[0] or new[1]>january(2027):
        raise ValueError("Overlapping samples")
    return dict(earlier=compare(old,[HOUR]),recent=compare(new,[HOUR,60]))


def forward(data,now):
    # Preserve the original prospective comparison and all its coverage guards.
    reference = frozen_forward(data,now)
    return dict(v399=reference,exploratory=compare(data,[HOUR,60],begin=january(2027)))


if __name__=="__main__":
    if sys.argv[1]=="--forward":
        if time.time()<january(2028):
            raise SystemExit("Calendar 2027 is incomplete")
        result = forward(load(sys.argv[2]),time.time())
    else:
        result = historical(archive(sys.argv[1]),load(sys.argv[2]))
    print(json.dumps(result,indent=2))
