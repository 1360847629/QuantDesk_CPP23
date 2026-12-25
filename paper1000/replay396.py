"""Fixed rebound filter, offline only. Report research aggregates in cents."""
import json
import statistics
import sys
from datetime import datetime, timezone
from replay395 import archive, breadth, decisions, load, replay, HOUR

DAY = 86400


def rebound(bar, previous):
    # Require reclaiming the prior close and 75% of the hourly selloff.
    return bar.close >= max(previous.close, bar.low + .75*(bar.opening-bar.low))


def metrics(start, end, marks):
    # Include idle UTC days. Exclude partial calendar days from Sharpe.
    last = 100000
    returns = []
    for day in range(start//DAY, (end-1)//DAY+1):
        value = marks.get(day, last)
        if day*DAY >= start and (day+1)*DAY <= end:
            returns.append(value/last-1)
        last = value
    vol = statistics.stdev(returns) if len(returns)>1 else 0
    return round(statistics.mean(returns)*365**.5/vol, 3) if vol else None


def study(data, minutes):
    start,end,prices,hours = data
    if minutes == 5:
        prices = {k:{t:p for t,p in d.items() if t%300==0} for k,d in prices.items()}
    sample = start,end,prices,hours
    signals = list(decisions(data,0,True))
    rules = {
        "original": signals,
        "breadth": [(t,k) for t,k in signals if breadth(hours,t) is True],
        "weak": [(t,k) for t,k in signals if breadth(hours,t) is False],
        "rebound396": [(t,k) for t,k in signals if rebound(hours[k][t],hours[k][t-HOUR])]
    }
    for name, selected in rules.items():
        for spread in (5,10):
            marks = {}

            def observe(t, value):
                marks[(t-1)//DAY] = value

            r = replay(sample, selected, spread, minutes, year_totals=True, observe=observe)
            if marks and marks[max(marks)] != 100000+r["net"]:
                raise ValueError("Ending equity mismatch")
            yield dict(rule=name, minutes=minutes, candidates=len(selected),
                       missing=sum(t+minutes*60 not in prices[k] for t,k in selected),
                       sharpe=metrics(start,end,marks), **r)


def gate(older):
    """Expanding training windows. Exclude signals without a full exit day."""
    start, end, prices, hours = older
    selected = [(t,k) for t,k in decisions(older,0,True)
                if rebound(hours[k][t],hours[k][t-HOUR])]
    for year in (2024,2025,None):
        cut = int(datetime(year,1,1,tzinfo=timezone.utc).timestamp()) if year else end
        prior = [(t,k) for t,k in selected if t+300+DAY < cut]
        train = replay((start,cut,prices,hours),prior,10,5)
        passed = train["closed"] >= 10 and train["without_best"] > 0
        yield dict(period=str(year or "recent"), training_closed=train["closed"],
                   stressed_without_best=train["without_best"], eligible=passed)


def evaluate(older, newer):
    if older[1] > newer[0]:
        raise ValueError("Overlapping samples")
    return dict(screen=list(gate(older)), earlier=list(study(older,5)),
                recent=list(study(newer,5))+list(study(newer,1)))


if __name__ == "__main__":
    print(json.dumps(evaluate(archive(sys.argv[1]),load(sys.argv[2])),indent=2))
