"""Research simulator only; no brokerage orders or production migration."""
import sqlite3
import json
import math
from stock_signals import SYMBOLS

MODELS = ("S1", "S2")
ORDER, ASSET, LOSS, DAILY = 25., 300., 25., 20.
FEE, SLIP = .001, .0005

def open_ledger(path, retired_equities):
    if len(retired_equities)!=2 or any(not math.isfinite(x) or x<0 for x in retired_equities):
        raise ValueError("invalid retired equities")
    capital = sum(retired_equities)-1000
    if not 0 <= capital <= 1000:
        raise ValueError("capital reconciliation required")
    db = sqlite3.connect(path, timeout=15)
    db.execute("CREATE TABLE IF NOT EXISTS stock_state(id INTEGER PRIMARY KEY, data TEXT)")
    with db:
        db.execute("INSERT OR IGNORE INTO stock_state VALUES(1,?)",(json.dumps(dict(initial=capital,cash=capital,positions={},models={m:dict(realized=0.,baseline=0.,day="",stop=False) for m in MODELS},stamp=0,fills=[])),))
    return db

def read(db):
    return json.loads(db.execute("SELECT data FROM stock_state WHERE id=1").fetchone()[0])

def step(db, stamp, session, quotes, signals):
    """Caller supplies validated regular-session ID and fresh next-observation bid/ask.
    All models share one cash balance; no real orders. Missing quotes block the step."""
    if not session or not isinstance(stamp,int):
        raise ValueError("session and timestamp required")
    with db:
        db.execute("BEGIN IMMEDIATE")
        s=read(db)
        if stamp<=s["stamp"]:
            return
        for a in SYMBOLS:
            bid,ask=quotes[a]
            if not (math.isfinite(bid) and math.isfinite(ask) and 0<bid<=ask):
                raise ValueError("invalid quote")
        pos=s["positions"]
        def pnl(m):
            return s["models"][m]["realized"]+sum(p["qty"]*quotes[k.split(":")[1]][0]*(1-SLIP)*(1-FEE)-p["cost"] for k,p in pos.items() if k.startswith(m+":"))
        for m in MODELS:
            model=s["models"][m]
            if model["day"]!=session:
                model.update(day=session,baseline=pnl(m))
        def blocked(m):
            model=s["models"][m]
            if pnl(m)<=-LOSS:
                model["stop"]=True
            return model["stop"] or pnl(m)-model["baseline"]<=-DAILY
        for m in MODELS:
            for a in SYMBOLS:
                k=m+":"+a
                if k in pos and (blocked(m) or signals.get(k)=="sell"):
                    p=pos[k]
                    price=quotes[a][0]*(1-SLIP)
                    qty=min(p["qty"],ORDER/price)
                    basis=p["cost"]*qty/p["qty"]
                    proceeds=qty*price*(1-FEE)
                    s["cash"]+=proceeds
                    s["models"][m]["realized"]+=proceeds-basis
                    p["qty"]-=qty
                    p["cost"]-=basis
                    if p["qty"]<=1e-12:
                        del pos[k]
                    s["fills"].append([stamp,k,"sell",qty,price])
        for m in MODELS:
            for a in SYMBOLS:
                k=m+":"+a
                if blocked(m) or k in pos or signals.get(k)!="buy":
                    continue
                price=quotes[a][1]*(1+SLIP)
                exposure=sum(p["qty"]*price for key,p in pos.items() if key.endswith(":"+a))
                budget=min(ORDER,s["cash"],max(0,ASSET-exposure))
                if budget<=0:
                    continue
                qty=budget/(price*(1+FEE))
                pos[k]=dict(qty=qty,cost=budget)
                s["cash"]-=budget
                s["fills"].append([stamp,k,"buy",qty,price])
        s["stamp"]=stamp
        db.execute("UPDATE stock_state SET data=? WHERE id=1",(json.dumps(s),))
