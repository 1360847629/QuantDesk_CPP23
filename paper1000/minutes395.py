"""Fetch the first minute of every event for entry timing sensitivity."""
import json
from concurrent.futures import ThreadPoolExecutor
from history395 import iso, HOUR, Bar, decisions

with open("history395.json") as src:
    start,end,raw,windows=json.load(src)
hours={k:{int(t)+HOUR:Bar(r[3],r[1],r[2],r[4],r[5]) for t,r in d.items()}
       for k,d in raw.items()}
events=list(decisions((start,end,{},hours),0,True))
import time
import urllib.request


def entry(event):
    t,k = event
    for length in (60, 240, 30):
        time.sleep(.45)
        url = (f"https://api.exchange.coinbase.com/products/{k}-USD/candles"
               f"?granularity=60&start={iso(t)}&end={iso(t+60*length)}")
        try:
            with urllib.request.urlopen(url,timeout=10) as resp:
                rows = json.load(resp)
            for row in rows:
                if row[0]==t and row[5]>0 and 0<row[1]<=row[4]<=row[2]:
                    return row[4]
        except (OSError,ValueError):
            continue
    return None


entries={k:{} for k in raw}
with ThreadPoolExecutor(max_workers=3) as pool:
    for (t,k),price in zip(events,pool.map(entry,events)):
        if price is not None:
            entries[k][t+60]=price
print("Observed",sum(map(len,entries.values())),"of",len(events))
with open("entries395.json","w") as out:
    json.dump(entries,out)
