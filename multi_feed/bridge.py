"""Read-only concurrent market data adapters; no broker order API."""
import concurrent.futures
import datetime as dt
import json
import os
import time
import urllib.request

def get(url, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent":"QuantDesk/1.0", **(headers or {})})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.load(r)

def timestamp(s):
    return int(dt.datetime.fromisoformat(s.replace("Z","+00:00")).timestamp()*1000)

def coinbase():
    for symbol in ("BTC-USD","ETH-USD"):
        q=get("https://api.exchange.coinbase.com/products/"+symbol+"/ticker")
        yield ("COINBASE",symbol,"L1",timestamp(q["time"]),float(q["bid"]),float(q["ask"]))

def alpaca():
    key=os.environ.get("APCA_API_KEY_ID")
    secret=os.environ.get("APCA_API_SECRET_KEY")
    if not key or not secret:
        return
    q=get("https://data.alpaca.markets/v2/stocks/quotes/latest?feed=iex&symbols=AAPL,NVDA,MSFT,TSLA,AMZN,AMD",
          {"APCA-API-KEY-ID":key,"APCA-API-SECRET-KEY":secret})
    for symbol,v in q["quotes"].items():
        yield ("ALPACA_IEX",symbol,"L1",timestamp(v["t"]),float(v["bp"]),float(v["ap"]))

def collect(adapter):
    try:
        for event in adapter():
            print(*event,flush=True)
    except Exception as exc:
        # Never log request headers or credentials.
        print(adapter.__name__,type(exc).__name__,file=__import__("sys").stderr)

if __name__=="__main__":
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        while True:
            list(pool.map(collect,(coinbase,alpaca)))
            time.sleep(5)
