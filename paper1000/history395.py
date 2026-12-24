"""Collect public Coinbase Exchange hourly data and five-minute signal windows."""
import datetime as dt
import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from replay394 import Bar, decisions, HOUR, DAY

START = int(dt.datetime(2023,1,1,tzinfo=dt.timezone.utc).timestamp())
END = int(dt.datetime(2025,12,22,tzinfo=dt.timezone.utc).timestamp())


def iso(t):
    return dt.datetime.fromtimestamp(t,dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch(job):
    asset,a,b,step = job
    url = (f"https://api.exchange.coinbase.com/products/{asset}-USD/candles"
           f"?granularity={step}&start={iso(a)}&end={iso(b)}")
    for i in range(5):
        time.sleep(.4*2**i)
        try:
            req = urllib.request.Request(url,headers={"User-Agent":"QuantDesk-research"})
            with urllib.request.urlopen(req,timeout=12) as resp:
                rows = json.load(resp)
            rows = [r for r in rows if a<=r[0]<b]
            if len(rows) >= .95*((b-a)//step):
                return asset,rows
        except (OSError,ValueError):
            pass
    raise RuntimeError("Insufficient public candles for "+asset+" "+iso(a))


def collect():
    raw = {"BTC":{}, "ETH":{}}
    windows = {k:{} for k in raw}
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = [(k,a,min(a+288*HOUR,END),HOUR) for k in raw
                for a in range(START,END,288*HOUR)]
        for k,rows in pool.map(fetch,jobs):
            raw[k].update({r[0]:r for r in rows if r[5]>0})
        hours = {k:{t+HOUR:Bar(r[3],r[1],r[2],r[4],r[5]) for t,r in d.items()}
                 for k,d in raw.items()}
        events = list(decisions((START,END,{},hours),0,True))
        print("Candidate windows",len(events),flush=True)
        jobs = [(k,t,min(t+295*300,END),300) for t,k in events]
        for k,rows in pool.map(fetch,jobs):
            windows[k].update({r[0]:r for r in rows if r[5]>0})
    with open("history395.json","w") as out:
        json.dump([START,END,raw,windows],out)


if __name__=="__main__":
    collect()
