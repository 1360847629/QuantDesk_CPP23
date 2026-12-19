"""Standalone cash-only Coinbase paper ledger. No broker integration."""
import argparse
import datetime as dt
import json
import math
import sqlite3
import subprocess
import time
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


def poll(db):
    diagnostics = {}
    end = int(time.time()) // 60 * 60
    for source in ("exchange", "advanced", "unbounded"):
        try:
            if source == "unbounded":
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
        status = process(db, data, time.time())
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


def step(db, stamp, marks, signals):
    with db:
        db.execute("BEGIN IMMEDIATE")
        s = read(db)
        if stamp <= s["stamp"]:
            return
        pos = s["positions"]
        day = dt.datetime.fromtimestamp(stamp, dt.timezone.utc).date().isoformat()
        if day != s["day"]:
            s.update(day=day, baseline=s["equity"])
            if s["stop"] == "daily":
                s["stop"] = ""

        def risk():
            s["equity"] = s["cash"] + sum(p["qty"] * marks[a] for a, p in pos.items())
            if s["equity"] <= START - 50:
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
                    fill(a, False, "exit", 200)
            if a in pos and pos[a]["qty"] * marks[a] > 300:
                while a in pos and pos[a]["qty"] * marks[a] > 300:
                    fill(a, False, "cap", min(200, pos[a]["qty"] * marks[a] - 299))
            if not s["stop"] and a not in pos and signals[a] in ("momentum", "reversion"):
                budget = min(200, s["cash"]) / (1 + FEE)
                if budget > 0:
                    fill(a, True, signals[a], budget)
        if s["stop"]:
            for a in list(pos):
                while a in pos:
                    fill(a, False, s["stop"], 200)
        s.update(stamp=stamp, marks=marks, signals=signals,
                 pnl=s["equity"] - START, daily=s["equity"] - s["baseline"],
                 unrealized=s["equity"] - START - s["realized"])
        db.execute("UPDATE state SET data=? WHERE id=1", (json.dumps(s),))


def process(db, data, now, replay=False):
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
        step(db, t, {a: data[a][t] for a in ASSETS}, signals)
    return "replayed" if replay else "fresh"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["run", "replay", "report"])
    parser.add_argument("--directory", type=Path, default=Path.home()/".quantdesk")
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    replay = args.mode == "replay"
    db = ledger(args.directory / ("replay.sqlite" if replay else "paper1000.sqlite"))
    while True:
        status = "report"
        latest, source, closes = {}, None, {}
        try:
            if args.mode == "run":
                status, source, closes = poll(db)
                latest = {a: t - 60 for a, t in closes[source].items()} if source else {}
            elif replay:
                data = {a: series(candles(a)) for a in ASSETS}
                latest = {a: max(v)-60 for a, v in data.items()}
                now = time.time()
                if replay:  # The newest returned candle may still be partial.
                    now = min(now, min(latest.values()))
                status = process(db, data, now, replay)
        except (subprocess.SubprocessError, ValueError, TypeError, OSError) as error:
            if replay:
                raise
            status = f"waiting: {error}"
        print(json.dumps(dict(heartbeat=int(time.time()), status=status,
                              source=source, closes=closes, latest_bar_open=latest, reserve=RESERVE, **read(db))), flush=True)
        if args.mode != "run":
            break
        time.sleep(30)


if __name__ == "__main__":
    main()
