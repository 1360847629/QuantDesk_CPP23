"""Fetch the first five minutes of every event for entry timing sensitivity."""
import json
from concurrent.futures import ThreadPoolExecutor
from history395 import fetch, HOUR, Bar, decisions

with open("history395.json") as src:
    start,end,raw,windows=json.load(src)
hours={k:{int(t)+HOUR:Bar(r[3],r[1],r[2],r[4],r[5]) for t,r in d.items()}
       for k,d in raw.items()}
events=list(decisions((start,end,{},hours),0,True))
# Request the full first hour for context and discard later observations.
jobs=[(k,t,t+HOUR,60) for t,k in events]
entries={k:{} for k in raw}
with ThreadPoolExecutor(max_workers=3) as pool:
    for (t,k),(asset,rows) in zip(events,pool.map(fetch,jobs)):
        entries[k][t+60]=next(r[4] for r in rows if r[0]==t and r[5]>0)
with open("entries395.json","w") as out:
    json.dump(entries,out)
