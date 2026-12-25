"""Daily v3.9.9 signals with a fixed seven-day leadership confirmation."""
import json
import random
import sys

from replay3910 import DAY, HOUR, archive, january, load, schedule, simulate


def confirms(hours,t,leader):
    moves = {}
    for k in ("BTC","ETH"):
        if t not in hours[k] or t-7*DAY not in hours[k]:
            return False
        moves[k] = hours[k][t].close/hours[k][t-7*DAY].close-1
    other = "BTC" if leader=="ETH" else "ETH"
    return moves[leader]>max(0,moves[other])


def daily(start,end,marks):
    last = 100000
    for d in range(start//DAY,(end-1)//DAY+1):
        value = marks.get(d,last)
        yield value-last
        last = value


def paired(candidate,base,block=28,reps=2000):
    """Resample aligned daily P&L differences over the observed horizon."""
    delta = [x-y for x,y in zip(candidate,base,strict=True)]
    n = len(delta)
    if n<block:
        return None
    rng = random.Random(3911)
    sums = [0]
    for x in delta+delta[:block]:
        sums.append(sums[-1]+x)
    draws = []
    for _ in range(reps):
        total = 0
        for offset in range(0,n,block):
            i = rng.randrange(n)
            total += sums[i+min(block,n-offset)]-sums[i]
        draws.append(total)
    draws.sort()
    return [draws[int(p*reps)] for p in (.025,.975)]


def compare(data,steps):
    base = [(t,s) for t,s in schedule(data) if t%DAY==0]
    filtered = [(t,s) for t,s in base if confirms(data[3],t,s["strength"])]
    rows = []
    for step in steps:
        for spread in (5,10):
            runs = {}
            paths = {}
            for name,events in (("benchmark",base),("confirmed",filtered)):
                def observe(start,end,marks):
                    paths[name] = list(daily(start,end,marks))
                runs[name] = simulate(data,events,"strength_14",spread,step,observe=observe)
                if sum(paths[name])!=runs[name]["net"]:
                    raise ValueError("daily reconciliation failed")
            rows.append(dict(**runs,delta=runs["confirmed"]["net"]-runs["benchmark"]["net"],
                             delta_band=paired(paths["confirmed"],paths["benchmark"])))
    return rows


def study(old,new):
    if old[1]>new[0] or new[1]>january(2027):
        raise ValueError("invalid research window")
    return dict(earlier=compare(old,[HOUR]),recent=compare(new,[HOUR,60]))


if __name__=="__main__":
    print(json.dumps(study(archive(sys.argv[1]),load(sys.argv[2])),indent=2))
