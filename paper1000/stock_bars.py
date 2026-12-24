"""Obtain daily adjusted research prices without using brokerage credentials."""
import datetime as dt
import json
import math
import time
import urllib.request
from zoneinfo import ZoneInfo

STOCKS = ("AAPL", "NVDA", "MSFT", "TSLA", "AMZN", "AMD")
MARKET = "SPY"
NY = ZoneInfo("America/New_York")


def stamp(date):
    return int(dt.datetime.fromisoformat(date).replace(tzinfo=NY).timestamp())


def prices(symbol):
    query = (f"/v8/finance/chart/{symbol}?interval=1d&period1={stamp('2017-01-01')}"
             f"&period2={stamp('2026-12-24')}&includePrePost=false&includeAdjustedClose=true")
    for host in ("query1", "query2", "query1"):
        try:
            req = urllib.request.Request("https://"+host+".finance.yahoo.com"+query,
                                         headers={"User-Agent":"Mozilla/5.0"})
            with urllib.request.urlopen(req,timeout=20) as response:
                result = json.load(response)["chart"]["result"][0]
            break
        except (OSError, ValueError, TypeError):
            time.sleep(3)
    else:
        raise RuntimeError("Unavailable daily history for "+symbol)
    if result["meta"]["symbol"]!=symbol or result["meta"]["currency"]!="USD":
        raise ValueError("Unexpected security")
    q = result["indicators"]["quote"][0]
    adjusted = result["indicators"]["adjclose"][0]["adjclose"]
    rows = {}
    for ts,op,cl,adj,vol in zip(result["timestamp"],q["open"],q["close"],adjusted,q["volume"],strict=True):
        day = dt.datetime.fromtimestamp(ts,NY).date().isoformat()
        if day in rows or not all(x and math.isfinite(x) and x>0 for x in (op,cl,adj,vol)):
            raise ValueError((symbol,day))
        rows[day] = [op*adj/cl,adj]
    print(symbol,len(rows),min(rows),max(rows),flush=True)
    return rows


if __name__ == "__main__":
    data = {}
    for symbol in (MARKET,)+STOCKS:
        data[symbol] = prices(symbol)
        time.sleep(1)
    with open("daily_equities.json","w") as f:
        json.dump(data,f)
