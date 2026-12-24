"""Compare fixed weekly variants using independent paper ledgers."""
from datetime import datetime, timezone
from pathlib import Path
import json
import sys
import simulator as sim
from research import weekly, history, v3


def utc(date):
    return int(datetime.fromisoformat(date).replace(tzinfo=timezone.utc).timestamp())


def run(data, interval, start, end, label):
    times = sorted(t for t in data["BTC"] if start <= t < end and t in data["ETH"])
    coverage = len(times)*interval/(end-start)
    if not .99 <= coverage <= 1:
        raise ValueError(f"Insufficient paired coverage {coverage}")
    print("COVERAGE", label, coverage, len(times), flush=True)
    for name, regime, adaptive in (("weekly",False,False), ("filter",True,False),
                                   ("trail",False,True), ("both",True,True)):
        for m in (1,2):
            result = weekly.replay(data,times,m,interval,regime,adaptive)
            print("RESULT",label,name,m,json.dumps(result,allow_nan=False),flush=True)


def main():
    if sys.argv[1] == "hourly":
        start, end = utc("2023-01-01"), utc("2025-12-01")
        data = {}
        for asset in sim.ASSETS:
            rows = history.collect(asset,start-121*weekly.DAY,end,3600)
            data[asset] = {r[0]+3600:r[4] for r in rows if r[5]>0}
            print("LOADED",asset,len(data[asset]),flush=True)
        run(data,3600,start,end,"earlier")
    else:
        data = {a:v3.load(Path(sys.argv[1])/(a+".json")) for a in sim.ASSETS}
        run(data,60,1788451860,1797912600+60,"reused")


if __name__ == "__main__":
    main()
