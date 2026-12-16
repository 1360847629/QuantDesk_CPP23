"""Optional private IEX capture. No broker order transport."""
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
import argparse
import hashlib
import json
import math
import os
import statistics
import time

URL = "wss://stream.data.alpaca.markets/v2/iex"
NAMES = ["SPY","QQQ","AAPL","MSFT","TLT"]
ROOT = Path.home()/".quantdesk"
DDL = """
CREATE TABLE IF NOT EXISTS qd_ticks (
    fingerprint text PRIMARY KEY, symbol text NOT NULL, event_time timestamptz NOT NULL,
    received timestamptz NOT NULL, kind text NOT NULL, payload jsonb NOT NULL);
CREATE INDEX IF NOT EXISTS qd_by_symbol_time ON qd_ticks(symbol,event_time DESC);
CREATE TABLE IF NOT EXISTS qd_fills (
    session text, seq integer, event_time timestamptz, symbol text, side text,
    price numeric, cash numeric, PRIMARY KEY(session,seq));
"""
INSERT = """INSERT INTO qd_ticks VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING"""


class Collector:
    def __init__(self,simulate=False):
        self.simulate=simulate
        self.started=time.time()
        self.session=str(time.time_ns())
        self.seen={}
        self.last={}
        self.delay=deque(maxlen=2000)
        self.times=deque(maxlen=50000)
        self.count=self.invalid=self.errors=self.duplicates=0
        self.cash=100000.0
        self.held=set()
        self.marks={}
        self.fills=[]
        self.archived=0
        self.day=None
        self.reset()

    def reset(self):
        self.series={s:deque(maxlen=21) for s in NAMES}
        self.pending={}
        self.previous={}
        self.quotes={}

    def accept(self,m,now):
        kind=m.get("T")
        if kind not in ("q","t"):
            return
        try:
            s=m["S"]
            date=datetime.fromisoformat(m["t"].replace("Z","+00:00"))
            ts=date.timestamp()
            values=[float(m[k]) for k in (("bp","ap","bs","as") if kind=="q" else ("p","s"))]
            if (s not in NAMES or not date.tzinfo or ts>now+2
                or not all(math.isfinite(x) and x>0 for x in values)
                or (kind=="q" and values[0]>values[1])):
                raise ValueError()
            raw=json.dumps(m,sort_keys=True,allow_nan=False)
        except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
            self.invalid+=1
            return
        key=hashlib.sha256(raw.encode()).hexdigest()
        if key in self.seen:
            self.duplicates+=1
            return
        if len(self.seen)>=10000:
            del self.seen[next(iter(self.seen))]
        self.seen[key]=None
        self.delay.append(max(0,now-ts)*1000)
        self.times.append(now)
        self.count+=1
        row=(key,s,date,datetime.fromtimestamp(now,timezone.utc),kind,raw)
        if kind!="q" or now-ts>5 or ts<=self.last.get(s,0):
            return row
        self.last[s]=ts
        bid,ask=values[:2]
        mid=(bid+ask)/2
        self.quotes[s]=[bid,ask,ts]
        self.marks[s]=bid
        if self.day!=date.date():
            self.day=date.date()
            self.pending.clear()
            for v in self.series.values(): v.clear()
            self.opening=self.nav()
            self.stopped=False
        if self.nav()<=self.opening-100:
            self.stopped=True
        intent=self.pending.pop(s,None)
        if self.simulate and intent and ts-intent[1]<=5:
            side=intent[0]
            gross=sum(self.quotes[k][1] for k in self.held if k in self.quotes)
            if side=="buy" and s not in self.held and not self.stopped and ask<=1000 and self.cash-ask>=95000 and gross+ask<=5000 and all(k in self.quotes and now-self.quotes[k][2]<=5 for k in self.held):
                self.held.add(s)
                self.cash-=ask
                self.fills.append((self.session,self.archived+len(self.fills),date,s,side,ask,self.cash))
            elif side=="sell" and s in self.held and bid<=1000:
                self.held.remove(s)
                self.cash+=bid
                self.fills.append((self.session,self.archived+len(self.fills),date,s,side,bid,self.cash))
        v=self.series[s]
        if ts-self.previous.get(s,ts)>5:v.clear()
        self.previous[s]=ts
        v.append(mid)
        if len(v)==21:
            move=mid/v[0]-1
            if abs(move)>.001:
                self.pending[s]=("buy" if move>0 else "sell",ts)
        return row

    def nav(self):
        return self.cash+sum(self.marks[k] for k in self.held)

    def status(self,now,connected):
        while self.times and self.times[0]<now-10:self.times.popleft()
        return dict(updated=now,connected=connected,quotes=self.quotes,received=self.count,
                    invalid=self.invalid,duplicates=self.duplicates,errors=self.errors,
                    rate=len(self.times)/10,p95=sorted(self.delay)[math.ceil(.95*len(self.delay))-1] if self.delay else None,
                    simulated=self.simulate,fills=self.archived+len(self.fills),signals={k:v[0] for k,v in self.pending.items()})


def publish(c,connected):
    path=ROOT/"stream.tmp"
    path.write_text(json.dumps(c.status(time.time(),connected),allow_nan=False))
    path.replace(ROOT/"stream.json")


def flush(db,rows,c,offset):
    if db:
        with db.transaction(),db.cursor() as cursor:
            if rows:cursor.executemany(INSERT,rows)
            if c.fills[offset:]:
                cursor.executemany("INSERT INTO qd_fills VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",c.fills[offset:])
    rows.clear()
    if len(c.fills)>1000:
        c.archived+=len(c.fills)
        c.fills.clear()
    return len(c.fills)


def run(simulate):
    import fcntl
    os.umask(0o077)
    ROOT.mkdir(exist_ok=True)
    with (ROOT/"stream.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        collect(simulate)


def collect(simulate):
    from websockets.sync.client import connect
    from websockets.exceptions import WebSocketException
    credentials=dict(action="auth",key=os.environ["QD_PAPER_KEY_ID"].strip(),
                     secret=os.environ["QD_PAPER_SECRET_KEY"].strip())
    db=None
    if os.getenv("QD_DATABASE_URL"):
        import psycopg
        db=psycopg.connect(os.environ["QD_DATABASE_URL"],autocommit=True)
        db.execute(DDL)
    c=Collector(simulate)
    rows=[]
    offset=0
    backoff=1
    try:
        while True:
            try:
                with connect(URL,proxy=None,open_timeout=10) as ws:
                    c.reset()
                    ws.send(json.dumps(credentials))
                    ready=False
                    deadline=time.monotonic()+15
                    last=0
                    while True:
                        try:batch=json.loads(ws.recv(timeout=1))
                        except TimeoutError:batch=[]
                        for msg in batch:
                            if msg.get("T")=="error":
                                raise ConnectionError("Provider rejected subscription")
                            if msg.get("msg")=="authenticated":
                                ws.send(json.dumps(dict(action="subscribe",quotes=NAMES,trades=NAMES)))
                            if msg.get("T")=="subscription":
                                ready=set(NAMES)<=set(msg.get("quotes",[])) and set(NAMES)<=set(msg.get("trades",[]))
                                if ready:backoff=1
                            if ready:
                                row=c.accept(msg,time.time())
                                if row:rows.append(row)
                        if not ready and time.monotonic()>deadline:raise TimeoutError()
                        if time.monotonic()-last>=1 or len(rows)>=500:
                            offset=flush(db,rows,c,offset)
                            publish(c,ready)
                            last=time.monotonic()
            except (WebSocketException,OSError,ValueError):
                c.errors+=1
                c.reset()
                publish(c,False)
                time.sleep(backoff)
                backoff=min(60,backoff*2)
    finally:
        publish(c,False)
        flush(db,rows,c,offset)
        if db:db.close()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--simulate",action="store_true",help="Local one-share hypothetical fills only")
    try:run(parser.parse_args().simulate)
    except KeyboardInterrupt:pass
