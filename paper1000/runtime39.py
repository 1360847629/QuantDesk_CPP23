"""Single private paper worker. No broker order interface."""
import datetime as dt
import hashlib
import json
import math
import os
import sqlite3
import time
import urllib.request
from decimal import Decimal, ROUND_DOWN
from zoneinfo import ZoneInfo

import adaptive as model
import simulator
import crypto391

CRYPTO = ("BTC", "ETH")
STOCKS = ("AAPL", "NVDA", "MSFT", "TSLA", "AMZN", "AMD")
NY = ZoneInfo("America/New_York")
MODELS = ("momentum", "mean_reversion")


def require(condition):
    if not condition:
        raise ValueError("validation failed")


def day(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).date().isoformat()


def legacy(db, schema):
    state, = db.execute(f"SELECT data FROM {schema}.state WHERE id=1").fetchone()
    s = json.loads(state)
    rows = db.execute(f"SELECT * FROM {schema}.trades ORDER BY rowid").fetchall()
    require(s["positions"] == {} and s["fills"] == len(rows))
    cash = 1000
    inventory = {}
    losses = dict.fromkeys(MODELS, 0.)
    for stamp, asset, side, strategy, reason, qty, price, fee, realized in rows:
        require(side in ("buy","sell") and qty > 0 and price > 0 and fee >= 0)
        sign = 1 if side == "buy" else -1
        cash -= sign * qty * price + fee
        inventory[asset] = inventory.get(asset, 0) + sign * qty
        key = "mean_reversion" if strategy == "reversion" else strategy
        require(key in MODELS)
        losses[key] += max(0, -realized)
    require(all(abs(q) < 1e-8 for q in inventory.values()))
    for amount in (s["cash"], s["equity"], 1000+s["pnl"], 1000+s["realized"],
                   1000+sum(row[-1] for row in rows)):
        require(abs(amount-cash) < .005)
    return s, rows, losses


def connect(directory):
    first, second = [directory / name for name in ("paper1000.sqlite","paper-v2.sqlite")]
    require(first.is_file() and second.is_file() and not first.samefile(second))
    db = sqlite3.connect(second.as_uri()+"?mode=rw", uri=True)
    db.execute("ATTACH DATABASE ? AS old", (first.as_uri()+"?mode=ro",))
    with db:
        db.execute("BEGIN IMMEDIATE")
        a, b = legacy(db,"old"), legacy(db,"main")
        require(a[1] and b[1] and not set(a[1]).intersection(b[1]))
        require(db.execute("SELECT count(*) FROM comparison").fetchone()[0] == 1)
        fingerprint = hashlib.sha256(json.dumps([a,b],sort_keys=True).encode()).hexdigest()
        db.execute("CREATE TABLE IF NOT EXISTS v39(id INTEGER PRIMARY KEY CHECK(id=1), origin TEXT, data TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS v39_events(seq INTEGER PRIMARY KEY, utc INTEGER, asset TEXT, side TEXT, strategy TEXT, details TEXT)")
        row = db.execute("SELECT origin,data FROM v39").fetchone()
        if row:
            require(row[0] == fingerprint)
            validate(db,json.loads(row[1]))
        else:
            require(not db.execute("SELECT 1 FROM v39_events LIMIT 1").fetchone())
            cash = math.floor((a[0]["cash"]+b[0]["cash"]-1000)*100+1e-7)
            require(cash >= 0)
            today = day(time.time())
            daily = sum(s["daily"] for s,_,_ in (a,b) if s["day"] == today)
            losses = {k:math.ceil(100*(a[2][k]+b[2][k])) for k in MODELS}
            s = dict(cash=cash, initial=cash, positions={}, seen={}, losses=losses,
                     baseline=cash-round(daily*100), day=today, fills=0, stopped=[],
                     halt=daily <= -20, cooldown={})
            db.execute("INSERT INTO v39 VALUES(1,?,?)",(fingerprint,json.dumps(s)))
    return db


def validate(db,s):
    require(s["cash"] >= 0 and set(s["losses"]) == set(MODELS))
    cash = s["initial"]
    rows = db.execute("SELECT side,details FROM v39_events").fetchall()
    for side, details in rows:
        f = json.loads(details)
        cash += (f["proceeds_cents"] if side=="sell" else -f["notional_cents"]) - f["fee_cents"]
    require(len(rows)==s["fills"] and cash == s["cash"])


def equity(s):
    return s["cash"] + sum(int(Decimal(p["qty"])*Decimal(str(p["bid"]))*100)
                           for p in s["positions"].values())


def tick(s, t, frames, write, policy=crypto391):
    pos = s["positions"]
    if day(t) != s["day"]:
        s.update(day=day(t), baseline=equity(s), halt=False)
    fresh = {k:v for k,v in frames.items() if t > s["seen"].get(k,0)}
    for k,(bars,bid,ask) in fresh.items():
        require(0 < bid <= ask and math.isfinite(ask))
        s["seen"][k] = t
        if k in pos:
            pos[k].update(bid=bid, stamp=t)

    def risk():
        if equity(s) <= s["baseline"]-2000:
            s["halt"] = True
        for key in MODELS:
            open_loss = sum(max(0,p["basis"]-int(Decimal(p["qty"])*Decimal(str(p["bid"]))*100))
                            for p in pos.values() if p["key"]==key)
            if s["losses"][key]+open_loss >= 2500 and key not in s["stopped"]:
                s["stopped"].append(key)

    risk()
    for k,p in list(pos.items()):
        if k not in fresh:
            continue
        bars,bid,ask = fresh[k]
        key = p["key"]
        ratio = bid / p["entry"]
        if k in CRYPTO:
            exit_now = policy.exit_due(p,t,bid)
        else:
            exit_now = (ratio <= .99 or ratio >= 1.02 or t-p["entered"] >= 3600
                        or model.signal(bars,True,True)[0]=="exit"
                        or (key=="mean_reversion" and len(bars)>=20 and bid>=sum(bars[-20:])/20))
        if s["halt"] or key in s["stopped"] or exit_now:
            qty = min(Decimal(p["qty"]), (Decimal(25)/Decimal(str(bid))).quantize(
                Decimal("0.00000001"),rounding=ROUND_DOWN))
            f = model.sell_fill(qty,p["qty"],p["basis"],bid)
            s["cash"] += f["proceeds_cents"]-f["fee_cents"]
            s["losses"][key] = model.record_realized_loss(s["losses"][key],f["realized_cents"])
            p.update(qty=f["remaining_quantity"],basis=f["remaining_basis_cents"])
            if not Decimal(p["qty"]):
                del pos[k]
            else:
                p["entered"] = 0
            s["cooldown"][k] = t+900
            write(t,k,"sell",key,f)
            s["fills"] += 1
            risk()
    for k,(bars,bid,ask) in fresh.items():
        if (s["halt"] or k in pos or t<s["cooldown"].get(k,0) or ask/bid>1.003
                or any(t-p["stamp"]>90 for p in pos.values())):
            continue
        if k in CRYPTO:
            candidate = policy.entry(bars,t,bid,ask,997)
            if not candidate:
                continue
            key,target = candidate
        else:
            action,key = model.signal(bars,stock=True)
            if action!="entry_candidate":
                continue
        if not model.entry_allowed(key,s["losses"],s["stopped"]):
            continue
        exposure = sum(p["basis"] for p in pos.values() if p["key"]==key)
        budget = min(997,2497-exposure-s["losses"][key],
                     1997+equity(s)-s["baseline"]-sum(p["basis"] for p in pos.values()))
        if budget < 100:
            continue
        if k in CRYPTO and not policy.entry(bars,t,bid,ask,budget):
            continue
        snap = model.LedgerSnapshot(s["cash"],-s["losses"][key],equity(s)-s["baseline"],True)
        if not model.check_entry(snap,2497,3,fresh_quote=True)[0]:
            continue
        f = model.buy_fill(s["cash"],budget,ask)
        s["cash"] = f["remaining_cash_cents"]
        pos[k] = dict(qty=f["quantity"],basis=f["notional_cents"]+f["fee_cents"],
                      key=key,bid=bid,entry=float(f["price"]),entered=t,stamp=t)
        if k in CRYPTO:
            pos[k]["target"] = target
        write(t,k,"buy",key,f)
        s["fills"] += 1
        risk()


def commit(db,t,frames):
    with db:
        db.execute("BEGIN IMMEDIATE")
        require(0 <= time.time()-t < 60)
        s = json.loads(db.execute("SELECT data FROM v39 WHERE id=1").fetchone()[0])
        def write(ts,k,side,key,f):
            db.execute("INSERT INTO v39_events VALUES(NULL,?,?,?,?,?)",(ts,k,side,key,json.dumps(f)))
        tick(s,t,frames,write)
        require(s["cash"] >= 0)
        db.execute("UPDATE v39 SET data=? WHERE id=1",(json.dumps(s),))


def epoch(x):
    return dt.datetime.fromisoformat(x.replace("Z","+00:00")).timestamp()


def stock_session(t):
    local = dt.datetime.fromtimestamp(t,NY)
    return local.weekday()<5 and 570<=local.hour*60+local.minute<960


def get(url,stock=False):
    headers = {"User-Agent":"QuantDesk","Cache-Control":"no-cache"}
    if stock:
        headers.update({"APCA-API-KEY-ID":os.environ["APCA_API_KEY_ID"],
                        "APCA-API-SECRET-KEY":os.environ["APCA_API_SECRET_KEY"]})
    with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=5) as r:
        return json.load(r)


def feed(k,t):
    if k in CRYPTO:
        base = "https://api.exchange.coinbase.com/products/"+k+"-USD/"
        data = simulator.traded_closes(get(base+"candles?granularity=60&start="+
            time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(t-240*60))+
            "&end="+time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(t))),t)
        q = get(base+"ticker")
        return data,float(q["bid"]),float(q["ask"]),epoch(q["time"])
    base = "https://data.alpaca.markets/v2/stocks/"+k+"/"
    start = time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(t-7*86400))
    rows = get(base+"bars?feed=iex&timeframe=1Min&sort=desc&limit=500&start="+start,True)["bars"]
    data = {int(epoch(r["t"]))+60:float(r["c"]) for r in rows
            if r["v"]>0 and epoch(r["t"])+60<=t and stock_session(epoch(r["t"]))}
    q = get(base+"quotes/latest?feed=iex",True)["quote"]
    return data,float(q["bp"]),float(q["ap"]),epoch(q["t"])


def replay(k,data):
    # Disposable historical validation in memory, never touches the worker account.
    times = sorted(data)
    require(len(times)>=80 and all(math.isfinite(x) and x>0 for x in data.values()))
    s = dict(cash=10000,initial=10000,positions={},seen={},losses=dict.fromkeys(MODELS,0),
             baseline=10000,day="",fills=0,stopped=[],halt=False,cooldown={})
    def check(t,k,side,key,f):
        require(0<=f.get("notional_cents",f.get("proceeds_cents"))<=2500)
    size = crypto391.WINDOW if k in CRYPTO else 61
    require(len(times)>size)
    for i in range(size,len(times)):
        window = times[i-size:i]
        price = data[times[i]]
        tick(s,times[i],{k:([data[x] for x in window],price,price)},check)
        require(0<=s["cash"]<=equity(s))


def run(directory):
    from concurrent.futures import ThreadPoolExecutor
    try:
        db = connect(directory)
    except Exception as error:
        print("V39 reconciliation blocked "+type(error).__name__,flush=True)
        raise SystemExit(1) from None
    print("V39 shared ledger reconciled",flush=True)
    checked = set()
    with ThreadPoolExecutor(max_workers=4) as pool:
        while True:
            t = int(time.time())//60*60
            frames = {}
            symbols = CRYPTO + (STOCKS if stock_session(t) or not checked.intersection(STOCKS) else ())
            jobs = {k:pool.submit(feed,k,t) for k in symbols}
            quotes = {}
            errors = set()
            for k,job in jobs.items():
                try:
                    data,bid,ask,stamp = job.result()
                    if k not in checked:
                        replay(k,data)
                        checked.add(k)
                    if k in STOCKS and not stock_session(t):
                        continue
                    size = crypto391.WINDOW if k in CRYPTO else 61
                    times = sorted(data)[-size:]
                    bars = [data[x] for x in times]
                    if (0<bid<=ask and math.isfinite(ask) and stamp>=t and times
                            and times[-1]<=t):
                        valid = (len(times)==size and t-times[-1]<=(120 if k in STOCKS else 0) and len(set(bars[-5:]))>1
                                 and times[-1]-times[0] <= (7200 if k in STOCKS else (size-1)*60)
                                 and all(math.isfinite(v) and v>0 for v in bars))
                        quotes[k] = (bars if valid else [],bid,ask,stamp)
                except Exception as error:
                    errors.add(type(error).__name__)
            now = time.time()
            for k,(bars,bid,ask,stamp) in quotes.items():
                if 0<=now-stamp<=45:
                    frames[k]=(bars,bid,ask)
            if frames and now-t<60:
                commit(db,t,frames)
            def status(group):
                if any(k in frames and frames[k][0] for k in group):
                    return "ready"
                if checked.intersection(group):
                    return "replayed_waiting_for_data"
                return "pending"
            print("V39 paper crypto="+status(CRYPTO)+" stocks="+status(STOCKS)+
                  " checks="+",".join(sorted(errors)),flush=True)
            time.sleep(max(2,t+75-time.time()))
