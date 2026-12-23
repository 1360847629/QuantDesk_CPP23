"""Read-only Alpaca IEX historical bars; no orders or paid feed."""
import argparse
import datetime as dt
import json
import os
import urllib.parse
import urllib.request
from pathlib import Path
from stock_signals import SYMBOLS

def collect(days):
    end=dt.datetime.now(dt.timezone.utc)-dt.timedelta(minutes=20)
    start=end-dt.timedelta(days=days)
    params=dict(symbols=",".join(SYMBOLS),timeframe="1Min",start=start.isoformat(),end=end.isoformat(),feed="iex",adjustment="raw",limit=10000)
    headers={"APCA-API-KEY-ID":os.environ["APCA_API_KEY_ID"],"APCA-API-SECRET-KEY":os.environ["APCA_API_SECRET_KEY"]}
    result={s:{} for s in SYMBOLS}
    seen=set()
    while True:
        url="https://data.alpaca.markets/v2/stocks/bars?"+urllib.parse.urlencode(params)
        with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=30) as response:
            payload=json.load(response)
        for symbol,bars in payload.get("bars",{}).items():
            for bar in bars:
                stamp=int(dt.datetime.fromisoformat(bar["t"].replace("Z","+00:00")).timestamp())
                if stamp%60 or not 0<bar["l"]<=bar["c"]<=bar["h"] or bar["v"]<=0:
                    raise ValueError("invalid bar")
                result[symbol][stamp]=bar
        token=payload.get("next_page_token")
        if not token:
            break
        if token in seen:
            raise ValueError("repeated page token")
        seen.add(token)
        params["page_token"]=token
    if any(not bars for bars in result.values()):
        raise ValueError("missing symbol history")
    return {"feed":"iex","start":start.isoformat(),"end":end.isoformat(),"bars":{s:[v[t] for t in sorted(v)] for s,v in result.items()}}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--days",type=int,default=90,choices=range(1,366))
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    data=collect(a.days)
    a.output.write_text(json.dumps(data))
    print(json.dumps({"feed":data["feed"],"counts":{s:len(v) for s,v in data["bars"].items()}}))
