"""Standalone cash-only Coinbase paper ledger. No broker integration."""
import argparse
import os
import urllib.request
import urllib.error
import v2
import datetime as dt
import json
import math
import sqlite3
import subprocess
import time
import threading
from pathlib import Path
from statistics import mean, pstdev

ASSETS = ("BTC", "ETH")
FEE, SLIP = .001, .0005
START, RESERVE = 1000, 99000


def candles(asset):
    if asset not in ASSETS:
        raise ValueError(asset)
    url = f"https://api.exchange.coinbase.com/products/{asset}-USD/candles?granularity=60"
    return public_get(url)


def public_get(url):
    return json.loads(subprocess.check_output(
        ["curl", "-q", "-fsS", "--max-time", "7", "-H", "Cache-Control: no-cache", url],
        timeout=9))


def recent(asset, source, end):
    start = end - 35 * 60
    if source == "exchange":
        def iso(t):
            return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        url = f"https://api.exchange.coinbase.com/products/{asset}-USD/candles"
        rows = public_get(f"{url}?granularity=60&start={iso(start)}&end={iso(end)}")
    else:
        url = f"https://api.coinbase.com/api/v3/brokerage/market/products/{asset}-USD/candles"
        payload = public_get(f"{url}?start={start}&end={end}&granularity=ONE_MINUTE")
        rows = [(int(c["start"]), float(c["low"]), float(c["high"]), float(c["open"]),
                 float(c["close"]), float(c["volume"])) for c in payload["candles"]]
    return traded_closes(rows, end)


def traded_closes(rows, end):
    return series(row for row in rows if row[0] + 60 <= end
                  and math.isfinite(row[5]) and row[5] > 0)


class TradeStream:
    """Track event-time closes, excluding the first partial minute after reconnect."""
    def __init__(self):
        self.lock = threading.Lock()
        self.state = "starting"
        self.last = {}
        self.bars = {a: {} for a in ASSETS}
        self.start = 0

    def reset(self, state, now):
        with self.lock:
            self.state = state
            self.start = int(now)//60*60 + 60
            self.last.clear()
            for bars in self.bars.values():
                bars.clear()

    def accept(self, trade, now):
        product = trade.get("product_id")
        if product not in ("BTC-USD", "ETH-USD"):
            return
        asset = product[:3]
        stamp = dt.datetime.fromisoformat(trade["time"].replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            return
        t = stamp.timestamp()
        price, size = float(trade["price"]), float(trade["size"])
        if not (0 < price < math.inf and 0 < size < math.inf and -2 <= now-t <= 15):
            return
        with self.lock:
            if t < self.last.get(asset, 0):
                return
            self.last[asset] = t
            if t >= self.start:
                bars = self.bars[asset]
                bars[int(t)//60*60+60] = price
                if len(bars) > 40:
                    del bars[min(bars)]

    def snapshot(self, now):
        with self.lock:
            data = {a: {t: p for t, p in bars.items() if t <= now-3}
                    for a, bars in self.bars.items()}
            info = dict(connection=self.state, trades=dict(self.last),
                        completed={a: len(v) for a, v in data.items()})
            ready = all(now-self.last.get(a, -math.inf) <= 30 for a in ASSETS)
            return info, data if ready else None

    def session(self, ws, advanced):
        products = [a+"-USD" for a in ASSETS]
        if advanced:
            for channel in ("market_trades", "heartbeats"):
                ws.send(json.dumps(dict(type="subscribe", product_ids=products, channel=channel)))
        else:
            ws.send(json.dumps(dict(type="subscribe", product_ids=products,
                                    channels=["matches", "heartbeat"])))
        opened = time.time()
        self.reset("advanced" if advanced else "exchange", opened)
        while True:
            msg = json.loads(ws.recv(timeout=12))
            now = time.time()
            if msg.get("type") == "error":
                raise ValueError("subscription rejected")
            if advanced and msg.get("channel") == "market_trades":
                for event in msg["events"]:
                    for trade in sorted(event["trades"], key=lambda x: x["time"]):
                        self.accept(trade, now)
            elif not advanced and msg.get("type") == "match":
                self.accept(msg, now)
            if any(now-self.last.get(a, opened) > 60 for a in ASSETS):
                raise TimeoutError("missing current trades")

    def run(self):
        from websockets.sync.client import connect
        endpoints = ("wss://ws-feed.exchange.coinbase.com", "wss://advanced-trade-ws.coinbase.com")
        attempt = 0
        while True:
            index = attempt % 2
            started = time.monotonic()
            try:
                with connect(endpoints[index], open_timeout=8, close_timeout=3) as ws:
                    self.session(ws, bool(index))
            except Exception as exc:
                error = f"{endpoints[index]} {type(exc).__name__}: {str(exc)[:100]}"
                self.reset(error, time.time())
                print(json.dumps(dict(websocket_error=error)), flush=True)
            attempt = (1-index) if time.monotonic()-started > 120 else attempt+1
            time.sleep(min(30, 2**min(attempt, 5)))


def poll(db, stream=None, shadow=None, retire_v1=False):
    diagnostics = {}
    end = int(time.time()) // 60 * 60
    if stream:
        diagnostics["ws_info"], live = stream.snapshot(time.time())
    else:
        live = None
    for source in ("websocket", "exchange", "advanced", "unbounded"):
        try:
            if source == "websocket":
                if live is None:
                    continue
                data = live
            elif source == "unbounded":
                data = {a: traded_closes(candles(a), end)
                        for a in ASSETS}
            else:
                data = {a: recent(a, source, end) for a in ASSETS}
            diagnostics[source] = {a: max(data[a], default=None) for a in ASSETS}
        except (subprocess.SubprocessError, ValueError, TypeError, KeyError, OSError,
                OverflowError) as exc:
            diagnostics[source] = type(exc).__name__
            continue
        # A feed may carry the last trade forward under new timestamps.
        flat = [a for a, bars in data.items() if len(bars) >= 5 and
                len({bars[t] for t in sorted(bars)[-5:]}) == 1]
        if flat:
            diagnostics[source]["flat"] = flat
            continue
        status = process(db, data, time.time(), shadow=shadow, retire_v1=retire_v1)
        if status == "fresh":
            return status, source, diagnostics
    return "waiting for fresh contiguous closes", None, diagnostics


def series(rows):
    result = {}
    for stamp, low, high, opening, close, volume in rows:
        if type(stamp) != int or stamp % 60 or not (0 < low <= close <= high
                                                    and math.isfinite(high)):
            raise ValueError("invalid candle")
        result[stamp + 60] = close
    return result


def signal(prices, holding):
    prior, last = prices[:-1], prices[-1]
    avg = mean(prior)
    if holding == "momentum":
        return "sell" if last < avg else "hold"
    if holding == "reversion":
        return "sell" if last >= avg else "hold"
    if last > max(prior) and last > avg * 1.001:
        return "momentum"
    if last < avg - max(2 * pstdev(prior), avg * .001):
        return "reversion"
    return "hold"


def ledger(path):
    db = sqlite3.connect(path, timeout=15)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS state(id INTEGER PRIMARY KEY, data TEXT);
    CREATE TABLE IF NOT EXISTS trades(
      utc INTEGER, asset TEXT, side TEXT, strategy TEXT, reason TEXT,
      quantity REAL, price REAL, fee REAL, realized REAL);
    """)
    with db:
        db.execute("INSERT OR IGNORE INTO state VALUES(1,?)", (json.dumps(dict(
            cash=START, positions={}, stamp=0, day="", baseline=START,
            pnl=0, daily=0, unrealized=0, equity=START, stop="", realized=0, fees=0, fills=0)),))
    return db


def read(db):
    return json.loads(db.execute("SELECT data FROM state WHERE id=1").fetchone()[0])


def step(db, stamp, marks, signals, plans=None, shared_offset=0, loss_limit=50, order_limit=200):
    with db:
        db.execute("BEGIN IMMEDIATE")
        s = read(db)
        if stamp <= s["stamp"]:
            return
        previous = s["equity"]
        pos = s["positions"]
        if plans is not None:
            s["models"] = plans
        day = dt.datetime.fromtimestamp(stamp, dt.timezone.utc).date().isoformat()
        if day != s["day"]:
            s.update(day=day, baseline=s["equity"])
            if s["stop"] == "daily":
                s["stop"] = ""

        def risk():
            s["equity"] = s["cash"] + sum(p["qty"] * marks[a] for a, p in pos.items())
            if s["equity"] <= START - loss_limit:
                s["stop"] = "cumulative"
            elif s["equity"] <= s["baseline"] - 20 and not s["stop"]:
                s["stop"] = "daily"

        def fill(a, buy, reason, dollars):
            price = marks[a] * (1 + SLIP if buy else 1 - SLIP)
            p = pos.setdefault(a, dict(qty=0, cost=0, strategy=reason))
            qty = dollars / price if buy else min(p["qty"], dollars / price)
            value = qty * price
            fee = value * FEE
            realized = 0
            if buy:
                if plans is not None:
                    p["entered"] = stamp
                s["cash"] -= value + fee
                p["cost"] += value + fee
                p["qty"] += qty
            else:
                basis = p["cost"] * (qty / p["qty"])
                realized = value - fee - basis
                s["cash"] += value - fee
                p["cost"] -= basis
                p["qty"] -= qty
                if not p["qty"]:
                    del pos[a]
                    if plans is not None:
                        s.setdefault("last_exit",{})[a] = stamp
            v2.record(s,a,value,realized,a not in pos)
            s["fees"] += fee
            s["realized"] += realized
            s["fills"] += 1
            db.execute("INSERT INTO trades VALUES(?,?,?,?,?,?,?,?,?)",
                       (stamp, a, "buy" if buy else "sell", p["strategy"],
                        reason, qty, price, fee, realized))
            risk()

        risk()
        for a in ASSETS:
            if a in pos and signals[a] == "sell":
                while a in pos:
                    fill(a, False, "exit", order_limit)
            if a in pos and pos[a]["qty"] * marks[a] > 300:
                while a in pos and pos[a]["qty"] * marks[a] > 300:
                    fill(a, False, "cap", min(order_limit, pos[a]["qty"] * marks[a] - 299))
            if not s["stop"] and a not in pos and signals[a] in ("momentum", "reversion"):
                limit = plans[a]["budget"] if plans is not None else order_limit
                budget = min(order_limit, limit, s["cash"], max(0, s["cash"] + shared_offset)) / (1 + FEE)
                if budget > 0:
                    fill(a, True, signals[a], budget)
        if s["stop"]:
            for a in list(pos):
                while a in pos:
                    fill(a, False, s["stop"], order_limit)
        v2.observe(s,previous,stamp)
        s.update(stamp=stamp, marks=marks, signals=signals,
                 pnl=s["equity"] - START, daily=s["equity"] - s["baseline"],
                 unrealized=s["equity"] - START - s["realized"])
        db.execute("UPDATE state SET data=? WHERE id=1", (json.dumps(s),))


def process(db, data, now, replay=False, shadow=None, retire_v1=False):
    # Use the previous 21 completed bars to decide, then fill at the next close.
    common = sorted(set.intersection(*(set(data[a]) for a in ASSETS)))
    closed = [t for t in common if t <= now]
    if not closed or (not replay and now - closed[-1] >= 90):
        return "waiting for fresh synchronized closes"
    for t in (closed if replay else closed[-1:]):
        window = range(t - 21 * 60, t, 60)
        if any(k not in data[a] for a in ASSETS for k in window):
            if replay:
                continue
            return "waiting for contiguous history"
        positions = read(db)["positions"]
        signals = {a: signal([data[a][k] for k in window],
                             positions.get(a, {}).get("strategy")) for a in ASSETS}
        marks = {a: data[a][t] for a in ASSETS}
        # V1 is retired in live paper trading; preserve its ledger unchanged.
        # Historical replay remains available for research only.
        if not retire_v1:
            step(db, t, marks, signals)
        if shadow is not None and (replay or not retire_v1):
            try:
                state = read(shadow)
                cost = ((1+SLIP)*(1+FEE))/((1-SLIP)*(1-FEE))-1
                decisions = {a: v2.decide([data[a][k] for k in window],state,a,t,cost)
                             for a in ASSETS}
                # Production has exactly one active ledger (V2). V1 is frozen.
                # Its net historical P/L offsets V2 cash; never mint a second pool.
                offset = 0
                if retire_v1:
                    retired = read(db)
                    if retired["positions"]:
                        raise ValueError("Retired ledger has open positions; migration blocked")
                    offset = retired["equity"] - START
                step(shadow,t,marks,{a:d[0] for a,d in decisions.items()},
                     {a:d[1] for a,d in decisions.items()},
                     shared_offset=offset, loss_limit=25 if retire_v1 else 50,
                      order_limit=25 if retire_v1 else 200)
            except Exception as error:
                if replay:
                    raise
                print(json.dumps(dict(v2_error=str(error))),flush=True)
    return "replayed" if replay else "fresh"


def stock_data_probe():
    """Read-only Alpaca IEX feed check; never submits broker orders."""
    key = os.environ.get("APCA_API_KEY_ID")
    secret = os.environ.get("APCA_API_SECRET_KEY")
    if not key or not secret:
        return {"status": "credentials_missing"}
    symbols = "AAPL,NVDA,MSFT,TSLA,AMZN,AMD"
    url = "https://data.alpaca.markets/v2/stocks/quotes/latest?feed=iex&symbols=" + symbols
    try:
        req = urllib.request.Request(url, headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret})
        with urllib.request.urlopen(req, timeout=8) as response:
            quotes = json.load(response).get("quotes", {})
        now = dt.datetime.now(dt.timezone.utc)
        fresh = []
        for symbol, quote in quotes.items():
            stamp = dt.datetime.fromisoformat(quote["t"].replace("Z", "+00:00"))
            if -2 <= (now-stamp).total_seconds() <= 120 and 0 < quote["bp"] <= quote["ap"]:
                fresh.append(symbol)
        return {"status": "fresh" if len(fresh)==6 else "partial_or_stale", "fresh_symbols": sorted(fresh), "feed": "iex"}
    except urllib.error.HTTPError as error:
        return {"status": "http_error", "code": error.code}
    except (OSError, ValueError, KeyError, TypeError):
        return {"status": "unavailable"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["run", "replay", "report"])
    parser.add_argument("--directory", type=Path, default=Path.home()/".quantdesk")
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    replay = args.mode == "replay"
    db = ledger(args.directory / ("replay.sqlite" if replay else "paper1000.sqlite"))
    shadow = ledger(args.directory / ("replay-v2.sqlite" if replay else "paper-v2.sqlite"))
    with shadow:
        shadow.execute("CREATE TABLE IF NOT EXISTS comparison(start INTEGER, equity REAL, fees REAL, fills INTEGER)")
        baseline = read(db)
        if not shadow.execute("SELECT 1 FROM comparison").fetchone():
            shadow.execute("INSERT INTO comparison VALUES(?,?,?,?)",
                           (baseline["stamp"],baseline["equity"],baseline["fees"],baseline["fills"]))
        start,equity,fees,fills = shadow.execute("SELECT * FROM comparison").fetchone()
     # Retirement is read-only even if a residual position exists.
    # Preserve it for reconciliation; never invent a liquidation price.
    while True:
        status = "report"
        latest, source, closes = {}, None, {}
        try:
            if args.mode == "run":
                status = "retired"
                if read(shadow)["positions"]:
                    marks = {}
                    for a in ASSETS:
                        url = "https://api.exchange.coinbase.com/products/" + a + "-USD/ticker"
                        req = urllib.request.Request(url, headers={"User-Agent":"QuantDesk"})
                        with urllib.request.urlopen(req, timeout=8) as response:
                            ticker = json.load(response)
                        observed = dt.datetime.fromisoformat(ticker["time"].replace("Z","+00:00")).timestamp()
                        bid = float(ticker["bid"])
                        if not (0 <= time.time()-observed <= 120 and math.isfinite(bid) and bid > 0):
                            raise ValueError("Retirement waiting for fresh bid")
                        marks[a] = bid
                    step(shadow, int(time.time()), marks, {a:"sell" for a in ASSETS},
                         loss_limit=25, order_limit=25)
            elif replay:
                data = {a: series(candles(a)) for a in ASSETS}
                latest = {a: max(v)-60 for a, v in data.items()}
                now = time.time()
                if replay:  # The newest returned candle may still be partial.
                    now = min(now, min(latest.values()))
                status = process(db, data, now, replay, shadow)
        except (subprocess.SubprocessError, ValueError, TypeError, OSError) as error:
            if replay:
                raise
            status = f"waiting: {error}"
        if args.mode == "run":
            # Only an allowlisted feed status may leave the private worker.
            probe = stock_data_probe().get("status")
            if probe not in ("credentials_missing","fresh","partial_or_stale","http_error","unavailable"):
                probe = "unknown"
            print(json.dumps(dict(heartbeat=int(time.time()), feed=probe)), flush=True)
            time.sleep(30)
            continue
        first,second = read(db),read(shadow)
        print(json.dumps(dict(version="V2",status="research" if replay else ("retired_pending_close" if second["positions"] else "retired"),comparison_start=start,
                              v1_change=first["equity"]-equity,v1_fees=first["fees"]-fees,
                              v1_fills=first["fills"]-fills,v1_metrics=v2.metrics(first),
                              shared_capital=START, shared_cash=first["equity"]-START+second["cash"],
                              shared_equity=first["equity"]-START+second["equity"],
                              individual_loss_limit=25 if not replay else 50,
                               maximum_order_size=25 if not replay else 200,
                              v2_metrics=v2.metrics(second),aligned=first["stamp"]==second["stamp"],
                              **{k:v for k,v in second.items() if k!="stats"})),flush=True)
        print(json.dumps(dict(version="V1",heartbeat=int(time.time()), status=status if replay else "retired",
                              source=source, closes=closes, latest_bar_open=latest, reserve=RESERVE, **read(db))), flush=True)
        break


if __name__ == "__main__":
    main()
