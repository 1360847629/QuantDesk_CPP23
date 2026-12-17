"""Read-only market data. One upstream socket shared by all dashboard requests."""
import ctypes as ct
import json
import os
from pathlib import Path
import threading
import time
import math
import controls
import watchlist
WATCH = watchlist.DEFAULT

URL = "wss://stream.data.alpaca.markets/v2/iex"
lock = threading.Lock()
quotes, trades = {}, {}
state = "REST"
engine = None
recorder = None
attempts = 0
count = 0


def configure():
    global engine
    lib = ct.CDLL(str(Path(__file__).with_name("quote_engine.so")))
    lib.update_quote.argtypes = [ct.c_uint]+[ct.c_double]*5
    lib.update_quote.restype = ct.c_bool
    lib.read_quote.argtypes = [ct.c_uint,ct.POINTER(ct.c_double)]
    lib.read_quote.restype = ct.c_bool
    lib.percentiles.argtypes = [ct.POINTER(ct.c_double)]
    lib.percentiles.restype = ct.c_uint
    lib.reset_feed.restype = None
    lib.processing_us.argtypes = lib.percentiles.argtypes
    lib.processing_us.restype = ct.c_uint
    engine = lib


def change(items):
    global WATCH
    items=watchlist.validate(items)
    watchlist.save(items)
    with lock:
        if WATCH!=items:
            WATCH=items
            clear("Updating subscriptions")


def reset(status):
    with lock:
        clear(status)


def clear(status):
    global state,count
    if recorder:
        recorder.submit({"reset":WATCH})
    quotes.clear()
    trades.clear()
    engine.reset_feed()
    count=0
    state=status


def event(m,now,active=None):
    global count
    s=m.get("S")
    kind=m.get("T")
    if s not in WATCH or kind not in ("q","t"):
        return
    ts=controls.stamp(m["t"])
    if not math.isfinite(ts) or ts>now+1:
        return
    with lock:
        if s not in WATCH or (active is not None and active!=WATCH):
            return
        if recorder:
            recorder.tick(m,now)
        book=quotes if kind=="q" else trades
        if s in book and ts<book[s][0]:
            return
        if kind=="q":
            b,a,bs,az=(float(m[k]) for k in ("bp","ap","bs","as"))
            if not engine.update_quote(WATCH.index(s),b,a,bs,az,1000*(now-ts)):
                quotes.pop(s,None)
                return
            quotes[s]=(ts,b,a,bs,az)
        else:
            p,n=float(m["p"]),int(m["s"])
            if not math.isfinite(p) or p<=0 or n<=0:
                return
            trades[s]=(ts,p,n)
        count+=1


def session(ws):
    global state
    def receive():
        batch=json.loads(ws.recv(timeout=10))
        if any(x["T"]=="error" for x in batch):
            raise ValueError("Provider rejected request")
        return batch
    if receive()[0].get("msg")!="connected":
        raise ValueError()
    ws.send(json.dumps(dict(action="auth",key=os.environ["QD_PAPER_KEY_ID"].strip(),
                            secret=os.environ["QD_PAPER_SECRET_KEY"].strip())))
    if receive()[0].get("msg")!="authenticated":
        raise ValueError()
    active=()
    while True:
        target=WATCH
        if active!=target:
            held=set(active)
            for action,symbols in (("unsubscribe",held-set(target)),("subscribe",set(target)-held)):
                if not symbols:
                    continue
                tickers=sorted(symbols)
                ws.send(json.dumps(dict(action=action,quotes=tickers,trades=tickers)))
                held=held-symbols if action=="unsubscribe" else held|symbols
                deadline=time.monotonic()+10
                while True:
                    batch=receive()
                    if any(x.get("T")=="subscription" and all(set(x.get(k,[]))==held
                           for k in ("quotes","trades")) for x in batch):
                        for m in batch:
                            event(m,time.time(),target)
                        break
                    if time.monotonic()>deadline:
                        raise TimeoutError()
            active=target
        with lock:
            if WATCH==active:
                state="Subscribed"
        try:
            batch=json.loads(ws.recv(timeout=.5))
        except TimeoutError:
            continue
        now=time.time()
        for m in batch:
            if m.get("T")=="error":
                raise ValueError()
            event(m,now,active)


def worker(connect):
    global attempts
    wait=1
    while True:
        reset("Connecting")
        begin=time.monotonic()
        try:
            with connect(URL,open_timeout=10,close_timeout=2,ping_interval=15,ping_timeout=15) as ws:
                session(ws)
        except Exception:
            # Avoid logging provider payloads or credentials.
            attempts+=1
            reset("Disconnected · retrying")
            if time.monotonic()-begin>60:
                wait=1
            time.sleep(wait)
            wait=min(60,wait*2)


def start(record=False,native=False):
    if native:
        from native_ws import connect
    else:
        from websockets.sync.client import connect
    global WATCH,recorder
    WATCH=watchlist.load()
    configure()
    if record:
        import tape
        recorder=tape.Recorder()
        print("Private capture",recorder.path,flush=True)
    threading.Thread(target=worker,args=(connect,),daemon=True).start()


def view(table):
    with lock:
        now=time.time()
        rows=[]
        for i,s in enumerate(WATCH):
            q,t=quotes.get(s),trades.get(s)
            fields=["—"]*7
            recent=q and 0<=now-q[0]<=30
            if recent:
                v=(ct.c_double*3)()
                engine.read_quote(i,v)
                fields=[f"{q[1]:.2f}",f"{q[3]:g}",f"{q[2]:.2f}",f"{q[4]:g}",
                        f"{v[0]:.2f}",f"{v[1]:+.1%}",f"{v[2]:.4f}"]
            age=f"{now-q[0]:.2f}s" if recent else ("Stale" if q else "Waiting")
            trade=f"{t[1]:.2f} × {t[2]} ({now-t[0]:.1f}s)" if t and 0<=now-t[0]<=30 else "—"
            rows.append([s,*fields,age,trade])
        p=(ct.c_double*4)()
        n=engine.percentiles(p)
        cpu=(ct.c_double*4)()
        engine.processing_us(cpu)
        label=f"{state} · {len(quotes)}/{len(WATCH)} quotes · {len(trades)}/{len(WATCH)} trades seen · {count} events · {attempts} retries"
    if recorder:
        label+=" · "+recorder.status
    latency=" · ".join(f"P{k} {v:.2f} ms" for k,v in zip([50,90,99,99.9],p)) if n else "Waiting for quotes"
    timing=" · ".join(f"P{k} {v:.2f} µs" for k,v in zip([50,90,99,99.9],cpu)) if n else "Waiting"
    return (f'<a href="/watch">Search stocks &amp; edit watchlist</a><p>C++ queue to calculation · {timing}</p>'
            f"<p>WebSocket · {label}</p><p>Quote age at receipt · {n} samples · {latency}</p>"
            "<p>Includes clock skew, feed and network delays. Values older than 30 seconds are hidden. "
            "Microprice weights the ask by bid size and the bid by ask size.</p>"+
            table(["Symbol","Bid","Bid lots","Ask","Ask lots","Spread","Imbalance","Microprice","Quote age","Trade × shares (age)"],rows,""))
