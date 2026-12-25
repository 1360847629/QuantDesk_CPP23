"""90-day observational study. No funded balance, account connection or broker."""
import json
import math
import os
import sqlite3
import time
from datetime import datetime
from decimal import Decimal, ROUND_DOWN
from statistics import fmean
from urllib.request import Request, urlopen

from adaptive import buy_fill, sell_fill

H = 3600
D = 24*H
ASSETS = ("BTC","ETH")


def public(asset, path):
    if asset not in ASSETS:
        raise ValueError("asset")
    url = "https://api.exchange.coinbase.com/products/"+asset+"-USD/"+path
    with urlopen(Request(url, headers={"User-Agent":"QuantDesk","Cache-Control":"no-cache"}),timeout=8) as response:
        return json.load(response)


def history(t):
    iso = lambda x: time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(x))
    data = {k:{} for k in ASSETS}
    for k in ASSETS:
        for end in range(t,t-30*D,-10*D):
            start = max(t-30*D-H,end-10*D-H)
            rows = public(k,f"candles?granularity=3600&start={iso(start)}&end={iso(end)}")
            for stamp,low,high,opening,close,volume in rows:
                if (start<=stamp<end and stamp%H==0 and 0<low<=close<=high<math.inf
                        and 0<volume<math.inf):
                    data[k][stamp+H]=close
            time.sleep(.25)
    return data


def choose(data,t):
    btc = data["BTC"]
    prior = [btc[x] for x in range(t-30*D,t,H) if x in btc]
    if len(prior)<684:
        raise ValueError("coverage")
    returns = {k:data[k][t]/data[k][t-14*D]-1 for k in ASSETS}
    if (btc[t]>fmean(prior) and max(returns.values())>=.02 and
            abs(returns["BTC"]-returns["ETH"])>=.01):
        return max(returns,key=returns.get)


def quotes():
    out = {}
    for k in ASSETS:
        q = public(k,"ticker")
        stamp = datetime.fromisoformat(q["time"].replace("Z","+00:00")).timestamp()
        bid,ask = float(q["bid"]),float(q["ask"])
        if not 0<bid<=ask<math.inf:
            raise ValueError("quote")
        out[k] = (bid,ask,stamp)
    return out


def open_study(directory, version="399"):
    if version not in ("399","3911"):
        raise ValueError("study")
    path = directory/f"shadow{version}.sqlite"
    if path.is_symlink():
        raise ValueError("path")
    fd = os.open(path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    os.close(fd)
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE IF NOT EXISTS observations(hour INTEGER PRIMARY KEY, data TEXT NOT NULL)")
    return db


def advance(db,now,prices,signal=None):
    t = now//H*H
    if any(not (0<=now-prices[k][2]<=60 and prices[k][2]>=t and
                0<prices[k][0]<=prices[k][1]<math.inf) for k in ASSETS):
        raise ValueError("stale")
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT hour,data FROM observations ORDER BY hour DESC LIMIT 1").fetchone()
        if row and row[0]>=t:
            return "ready"
        s = json.loads(row[1])["state"] if row else dict(start=now,position=None,
            pending=None,net=0,loss=0,fees=0,day=-1,closed=0,complete=False)
        end = s["start"]+90*D
        if s["complete"]:
            return "complete"
        if s["day"]!=now//D:
            s.update(day=now//D,baseline=s.get("equity",0))
        p = s["position"]
        fill = None
        pending = s["pending"]
        s["pending"]=None
        if p:
            bid = prices[p["asset"]][0]
            if now>=end or now>=p["entered"]+14*D or bid<=.9*p["entry"] or p.get("closing"):
                qty = min(Decimal(p["qty"]),(Decimal(25)/Decimal(str(bid))).quantize(
                    Decimal("0.00000001"),rounding=ROUND_DOWN))
                fill = sell_fill(qty,p["qty"],p["basis"],bid)
                fill.update(asset=p["asset"],side="sell")
                gain = fill["realized_cents"]
                s["net"]+=gain
                s["loss"]+=max(0,-gain)
                p.update(qty=fill["remaining_quantity"],basis=fill["remaining_basis_cents"],closing=True)
                if not Decimal(p["qty"]):
                    s["position"]=None
                    s["closed"]+=1
        elif pending and pending["due"]==t and now-t<300 and now+14*D<end:
            k = pending["asset"]
            bid,ask,_ = prices[k]
            budget = min(997,2497-s["loss"],1997+s["net"]-s["baseline"])
            if budget>=500 and ask/bid<=1.003:
                # Only the hypothetical ticket size is passed to the fill calculator.
                fill = buy_fill(budget+3,budget,ask)
                fill.pop("remaining_cash_cents")
                fill.update(asset=k,side="buy")
                s["position"]=dict(asset=k,qty=fill["quantity"],entered=now,
                    entry=float(fill["price"]),basis=fill["notional_cents"]+fill["fee_cents"])
        if fill:
            s["fees"]+=fill["fee_cents"]
        if (not p and not s["position"] and t%D==0 and now-t<300 and signal in ASSETS
                and t+H+14*D<end and s["loss"]<2500):
            s["pending"]=dict(due=t+H,asset=signal)
        pos = s["position"]
        s["equity"]=s["net"]
        if pos:
            s["equity"]+=int(Decimal(pos["qty"])*Decimal(str(prices[pos["asset"]][0]))*100)-pos["basis"]
        s["complete"]=now>=end and not pos
        db.execute("INSERT INTO observations VALUES(?,?)",(t,json.dumps(dict(
            observed=now,state=s,quotes=prices,signal=signal,fill=fill),allow_nan=False)))
    return "complete" if s["complete"] else "ready"


def run(directory, version="399", selector=choose):
    label = "Shadow"+version
    delay = 10 if version=="399" else 20
    db = None
    t = next_check = 0
    while True:
        try:
            if db is None:
                db = open_study(directory,version)
            now = int(time.time())
            t = now//H*H
            signal = None
            if now>=next_check:
                # Probe historical coverage on startup and at daily decision time.
                decision = t if t%D==0 and now-t<300 else t//D*D
                try:
                    candidate = selector(history(decision),decision)
                except Exception as exc:
                    print(label+" coverage pending "+type(exc).__name__,flush=True)
                    if now-t<300 and t%D==0 and now-t<220:
                        time.sleep(30)
                        continue
                    candidate = None
                else:
                    print(label+" coverage verified",flush=True)
                if decision==t and now-t<300:
                    signal = candidate
                next_check = (t//D+1)*D
            live = quotes()
            now = int(time.time())
            if now//H*H!=t:
                next_check=0
                continue
            status = advance(db,now,live,signal)
            print(label+" "+status,flush=True)
            if status=="complete":
                db.close()
                return
            time.sleep(max(1,t+H+delay-time.time()))
        except Exception as exc:
            if t%D==0:
                next_check=0
            print(label+" waiting "+type(exc).__name__,flush=True)
            time.sleep(60)
