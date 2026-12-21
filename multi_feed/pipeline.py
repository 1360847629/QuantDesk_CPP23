"""Read-only research pipeline; run with compiled native_ws executable."""
import json
import os
import queue
import subprocess
import threading
import time
from decimal import Decimal
from normalize import quote, CrossVenue, alpaca_quotes
from coinbase_book import Books
from kraken_book import KrakenBooks
from binance_book import Depth, snapshot

def main(binary):
    events=queue.Queue(maxsize=4096)
    venues=["coinbase","kraken","binanceus"]
    if os.getenv("APCA_API_KEY_ID") and os.getenv("APCA_API_SECRET_KEY"): venues.append("alpaca")
    processes=[]
    stop=threading.Event()
    def reader(venue,p):
        try:
            for line in p.stdout:
                if stop.is_set(): break
                events.put((venue,line.strip(),time.monotonic_ns()))
        finally:
            events.put((venue,"RESET "+venue,time.monotonic_ns()))
    cb,kb,bb=Books(),KrakenBooks(),{}
    cross=CrossVenue()
    names={"coinbase":"COINBASE","kraken":"KRAKEN","binanceus":"BINANCEUS","alpaca":"ALPACA_IEX"}
    try:
        for venue in venues:
            p=subprocess.Popen([binary,venue],stdout=subprocess.PIPE,text=True)
            processes.append(p)
            threading.Thread(target=reader,args=(venue,p),daemon=True).start()
        while True:
            venue,line,received_ns=events.get()
            try:
                prefix,payload=line.split(" ",1)
                if prefix=="RESET":
                    cross.reset(names[venue])
                    if venue=="coinbase": cb.reset()
                    elif venue=="kraken": kb.reset()
                    elif venue=="binanceus": bb.clear()
                    continue
                m=json.loads(payload,parse_float=Decimal)
                rows=[]
                if venue=="coinbase":
                    r=cb.apply(m)
                    if r: rows=[r]
                elif venue=="kraken":
                    for r in kb.apply(m):
                        b=kb.books[r["symbol"]]
                        r["bid_size"]=b["bids"][Decimal(r["bid"])]
                        r["ask_size"]=b["asks"][Decimal(r["ask"])]
                        rows.append(r)
                elif venue=="binanceus" and m.get("e")=="depthUpdate":
                    s=m["s"]
                    if s not in ("BTCUSDT","ETHUSDT"): continue
                    d=bb.setdefault(s,Depth())
                    if d.seq is None:d.snapshot(snapshot(s))
                    r=d.apply(m)
                    if r:rows=[r]
                elif venue=="alpaca":
                    rows=list(alpaca_quotes(m))
                for r in rows:
                    q=r if "received" in r else quote(r["venue"],r["symbol"],r["bid"],r["ask"],r["bid_size"],r["ask_size"])
                    cross.update(q)
                    spread=cross.spread(q["symbol"])
                    print(json.dumps({"quote":q,"cross_venue":spread,"local_processing_ns":time.monotonic_ns()-received_ns},default=str),flush=True)
            except (ValueError,KeyError,TypeError,ArithmeticError,OSError):
                cross.reset(names[venue])
                if venue=="coinbase":cb.reset()
                elif venue=="kraken":kb.reset()
                elif venue=="binanceus":bb.clear()
    finally:
        stop.set()
        for p in processes:p.terminate()
        for p in processes:
            try:p.wait(timeout=3)
            except subprocess.TimeoutExpired:p.kill();p.wait()

if __name__=="__main__":
    import sys
    main(sys.argv[1])
