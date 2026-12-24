"""Fixed comparisons on historical candles only. No broker or disk ledger."""
import json
import sys
from pathlib import Path
from research.regime_check import utc, history, weekly, sim, v3


def compare(data, start, end, step, name):
    times = sorted(t for t in data["BTC"] if start <= t < end and t in data["ETH"])
    coverage = len(times)*step/(end-start)
    print("COVERAGE", name, coverage, len(times), flush=True)
    if not .99 <= coverage <= 1:
        raise ValueError("Incomplete paired history")
    for mode in ("strict", "scaled", "unfiltered"):
        for cost in (1,2):
            result = weekly.replay(data, times, cost, step, regime=mode=="strict",
                                   adaptive=True, scaled=mode=="scaled")
            print("RESULT", name, mode, cost, json.dumps(result, allow_nan=False), flush=True)


def main(compare=compare):
    period = sys.argv[1]
    if period == "minute":
        data = {a:v3.load(Path("/tmp/history")/(a+".json")) for a in sim.ASSETS}
        compare(data,1788451860,1797912660,60,"reused")
    else:
        dates = {"independent": ("2018-01-01","2020-01-01"),
                 "early": ("2020-01-01","2022-09-01"),
                 "late": ("2023-01-01","2025-12-01"),
                 "recent": ("2025-12-01","2026-12-22")}
        start,end = map(utc,dates[period])
        data = {}
        for a in sim.ASSETS:
            rows = history.collect(a,start-121*weekly.DAY,end,3600)
            data[a] = {r[0]+3600:r[4] for r in rows if r[5]>0}
        compare(data,start,end,3600,period)


if __name__ == "__main__":
    main()
