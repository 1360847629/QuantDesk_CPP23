"""Research only: collect completed Coinbase candles, no credentials or orders."""
import argparse
import datetime as dt
import json
import time
import urllib.request
import urllib.parse
from pathlib import Path

def collect(asset, start, end, interval=60):
    rows = {}
    for lo in range(start, end, 299*interval):
        hi = min(end, lo+299*interval)
        params = urllib.parse.urlencode(dict(granularity=interval,
            start=dt.datetime.fromtimestamp(lo,dt.timezone.utc).isoformat(),
            end=dt.datetime.fromtimestamp(hi,dt.timezone.utc).isoformat()))
        url = f"https://api.exchange.coinbase.com/products/{asset}-USD/candles?"+params
        for attempt in range(5):
            try:
                with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"QuantDesk-research"}),timeout=30) as r:
                    batch=json.load(r)
                if not isinstance(batch,list):
                    raise ValueError("Unexpected response")
                break
            except (OSError,ValueError):
                if attempt==4: raise
                time.sleep(2**attempt)
        for row in batch:
            t,low,high,opening,close,volume=row
            if lo<=t<hi and t%interval==0 and 0<low<=min(opening,close)<=max(opening,close)<=high and volume>=0:
                if t in rows and rows[t]!=row:
                    raise ValueError("Conflicting candle")
                rows[t]=row
        time.sleep(.4)
    return [rows[t] for t in sorted(rows)]

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--days",type=int,default=90)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--end",type=int,default=None)
    a=p.parse_args()
    end=a.end or int(time.time())//60*60
    if not 1<=a.days<=365 or end%60 or end>int(time.time())//60*60:
        p.error("Invalid completed candle interval")
    start=end-a.days*86400
    a.output.mkdir(parents=True,exist_ok=True)
    manifest={"provider":"Coinbase Exchange","start":start,"end_exclusive":end,"granularity":60,"assets":{}}
    for asset in ("BTC","ETH"):
        rows=collect(asset,start,end)
        (a.output/(asset+".json")).write_text(json.dumps(rows))
        manifest["assets"][asset]={"observed":len(rows),"missing":a.days*1440-len(rows)}
    (a.output/"manifest.json").write_text(json.dumps(manifest,indent=2))
    print(json.dumps(manifest))
if __name__=="__main__":
    main()

