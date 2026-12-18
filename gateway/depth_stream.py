"""Single-user private depth. A bounded, volatile replay buffer per symbol."""
from html import escape
import ctypes as ct
from decimal import Decimal
import json, time, threading, math, statistics
from collections import deque
from pathlib import Path

URL="wss://webapi-quote.moomoo.com/ws"
native_lock=threading.Lock()

def load_engine():
    try:
        lib=ct.CDLL(str(Path(__file__).with_name("quote_engine.so")))
        lib.update_quote.argtypes=[ct.c_uint]+[ct.c_double]*5
        lib.update_quote.restype=ct.c_bool
        lib.read_quote.argtypes=[ct.c_uint,ct.POINTER(ct.c_double)]
        lib.read_quote.restype=ct.c_bool
        return lib
    except (OSError,AttributeError):
        return None

engine=load_engine()

def flow(prev,now):
    if not prev:return None
    b,a,x,y=now
    B,A,X,Y=prev
    return (x if b>=B else 0)-(X if b<=B else 0)-(y if a<=A else 0)+(Y if a>=A else 0)

UNNAMED="Venue unspecified · individual snapshot"

def frame(msg,code):
    if msg.get("type")!="ORDER_BOOK" or msg.get("symbol")!=code:return
    d=msg["data"]
    venue=d.get("exchange") or msg.get("exchange")
    # Never merge anonymous pushes from potentially different exchanges.
    if not venue:venue=UNNAMED
    return dict(exchange=str(venue),exchange_data_time_ms=int(d.get("data_time_ms") or d.get("exchange_data_time_ms") or 0),
                bid_flag=1,ask_flag=1,bid_list=d["bid_list"],ask_list=d["ask_list"],
                order_volume_precision=d.get("order_volume_precision",0))

class InvalidDepth(ValueError):
    """Only fixed diagnostic labels may be sent to the UI."""

def normalize(book):
    # Venue pushes may contain several participant rows at one price.
    result=dict(book)
    precision=int(book.get("order_volume_precision") or 0)
    if not 0<=precision<=9:raise InvalidDepth("Invalid volume precision")
    result["order_volume_precision"]=precision
    for side in ("bid","ask"):
        key=side+"_list"
        rows=book[key]
        if not isinstance(rows,list):raise InvalidDepth("Invalid level list")
        totals={}
        for row in rows:
            p=Decimal(str(row["price"]))
            q=Decimal(str(row["volume"]))
            if not p.is_finite() or not q.is_finite():raise InvalidDepth("Nonfinite level")
            if p==0 and q==0:continue
            if not 0<p<10**9:raise InvalidDepth("Invalid "+side+" price")
            if not 0<=q<10**22:raise InvalidDepth("Invalid "+side+" size")
            if q:totals[p]=totals.get(p,Decimal(0))+q
        result[key]=[dict(price=p,volume=totals[p]) for p in sorted(totals,reverse=side=="bid")]
    if result["bid_list"] and result["ask_list"] and result["bid_list"][0]["price"]>result["ask_list"][0]["price"]:
        raise InvalidDepth("Crossed book")
    return result

class Feed:
    def __init__(self,code,token,until,render):
        self.code,self.token,self.until,self.render=code,token,until,render
        self.stop=threading.Event()
        self.lock=threading.Lock()
        self.last_seen=time.monotonic()
        self.history=deque(maxlen=500)
        self.last={}
        self.latest={}
        self.costs=deque(maxlen=1024)
        self.count=0
        self.mode="Connecting"
        self.reason=""
        self.status="Starting"
        self.pushes=0
        self.rejected=0
        self.problem=""
        self.retry=0

    def active(self):
        return not self.stop.is_set() and time.time()<self.until and time.monotonic()-self.last_seen<25

    def ingest(self,book,mode):
        stamp=int(book.get("exchange_data_time_ms") or 0)
        venue=str(book.get("exchange") or "Provider")
        if not -2000<=time.time()*1000-stamp<=15000:
            if mode=="WebSocket":self.status="Missing or stale book time"
            return
        if mode=="WebSocket":book=normalize(book)
        page=self.render({"data":[dict(code=self.code,books=[book])]},self.code)
        with self.lock:
            if mode=="REST snapshots" and self.mode=="WebSocket" and self.fresh():return
            if "<table>" not in page:
                if mode=="WebSocket":self.status="Push lacks multi-level depth"
                if mode==self.mode:
                    self.latest.pop(venue,None)
                    self.last.pop(venue,None)
                return
            if mode!=self.mode:
                self.latest.clear()
                self.last.clear()
                self.mode=mode
            if mode=="WebSocket":self.status="Receiving depth"
            b,a=book["bid_list"][0],book["ask_list"][0]
            scale=10**int(book.get("order_volume_precision",0))
            top=(float(b["price"]),float(a["price"]),float(b["volume"])/scale,float(a["volume"])/scale)
            old=self.last.get(venue)
            if old and (stamp<old[0] or (stamp==old[0] and page==old[2])):return
            delta=flow(old[1] if venue!=UNNAMED and old and stamp-old[0]<=15000 else None,top)
            extra="Best-level OFI "+("—" if delta is None else f"{delta:+g} shares")
            if engine:
                result=(ct.c_double*3)()
                with native_lock:
                    t=time.perf_counter_ns()
                    if not engine.update_quote(0,*top,max(0,time.time()*1000-stamp)) or not engine.read_quote(0,result):
                        raise ValueError()
                    self.costs.append((time.perf_counter_ns()-t)/1000)
                extra+=f" · C++ microprice ${result[2]:.4f}"
            self.last[venue]=(stamp,top,page)
            self.latest[venue]=(stamp,page.replace("<div>","<p>"+extra+"</p><div>",1))
            self.count+=1
            self.history.append((self.count,mode,self.latest[venue][1]))

    def run(self):
        delay=2
        while self.active():
            phase="Socket connection"
            try:
                from websockets.sync.client import connect
                with connect(URL,open_timeout=6,close_timeout=2,ping_interval=15,ping_timeout=10) as ws:
                    phase="Authorization"
                    ws.send(json.dumps(dict(action="auth",data=dict(auth_type="oauth2",authorization="Bearer "+self.token))))
                    reply=json.loads(ws.recv(timeout=6))
                    if reply.get("ret_code",0) or not (reply.get("session_id") or (reply.get("data") or {}).get("session_id")):
                        raise ValueError()
                    phase="Subscription"
                    self.status="Waiting for order books"
                    ws.send(json.dumps(dict(id="qd",action="subscribe",order_book=[self.code])))
                    last=time.monotonic()
                    while self.active():
                        if time.monotonic()-last>15:raise TimeoutError()
                        try:msg=json.loads(ws.recv(timeout=1))
                        except TimeoutError:continue
                        if msg.get("ret_code",0) or msg.get("skipped"):
                            phase="Subscription rejected"
                            raise ValueError()
                        if msg.get("type")!="ORDER_BOOK":continue
                        phase="Book decoding"
                        if msg.get("symbol")!=self.code:continue
                        self.pushes+=1
                        last=time.monotonic()
                        try:
                            self.ingest(frame(msg,self.code),"WebSocket")
                        except (ValueError,KeyError,TypeError,ArithmeticError,AttributeError) as err:
                            self.rejected+=1
                            self.problem=str(err) if isinstance(err,InvalidDepth) else "Invalid fields ("+type(err).__name__+")"
                            self.status="Skipped update"
                            continue
                        phase="Stream"
                        delay=2
                    ws.send(json.dumps(dict(id="end",action="unsubscribe",order_book=[self.code])))
            except Exception as exc:
                self.status=phase+" · "+type(exc).__name__+" · retrying"
                with self.lock:
                    if self.mode=="WebSocket":
                        self.latest.clear()
                        self.last.clear()
                self.reason="Stream unavailable"
                if self.stop.wait(delay):break
                delay=min(60,delay*2)
        self.stop.set()

    def fresh(self):
        return [html for stamp,html in self.latest.values() if -2000<=time.time()*1000-stamp<=15000]

    def view(self,post,index=None):
        self.last_seen=time.monotonic()
        with self.lock:
            if index is not None:
                saved=next((x for x in self.history if x[0]==index),None)
                return ("<h2>REPLAY · "+saved[1]+" · event "+str(index)+"</h2>"+saved[2]) if saved else "Event expired from memory."
            fallback=(self.mode!="WebSocket" or not self.fresh()) and time.monotonic()>=self.retry
        if fallback:
            self.retry=time.monotonic()+3
            try:
                payload=post("/api/v1.0/quote/order-book",{"code":self.code},self.token)
                item,=payload["data"]
                if item["code"]!=self.code:raise ValueError()
                for book in item["books"]:
                    with self.lock:
                        if self.mode=="WebSocket" and self.fresh():break
                    self.ingest(book,"REST snapshots")
            except Exception:self.reason="Snapshot unavailable"
        with self.lock:
            costs=sorted(self.costs)
            stats=(f"C++ round trip · p50 {statistics.median(costs):.1f} µs · p99 {costs[math.ceil(.99*len(costs))-1]:.1f} µs · n={len(costs)}"
                   if costs else "C++ timing unavailable")
            rows=self.fresh()
            label=self.mode if rows else "Waiting for fresh multi-level data"
            return (f'<aside data-count="{self.count}">{label} · {self.count} events · {stats}<br>WebSocket · {escape(self.status)} · {self.pushes} book messages · {self.rejected} rejected {escape(self.problem)}</aside>'+
                    ("".join(rows) or "Check market hours and permissions. "+self.reason))
