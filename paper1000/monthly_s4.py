"""Monthly S4 signal using only completed New York sessions."""
import datetime as dt
import math
import time
from statistics import fmean, stdev
from urllib.parse import urlencode

from runtime39 import get, NY, STOCKS, require

UNIVERSE = ("SPY", *STOCKS)


def select(h, prior=None):
    def change(p):
        return p[-1]/p[-64]-1
    hurdle = max(0, change(h["SPY"]))
    scores = {}
    for name in STOCKS:
        p = h[name]
        excess = change(p)-hurdle
        if excess > 0 and p[-1] > fmean(p[-200:]):
            sigma = stdev(b/a-1 for a,b in zip(p[-64:-1], p[-63:]))*math.sqrt(252)
            scores[name] = excess/max(.01, sigma)
    best = max(scores, key=scores.get, default=None)
    if prior in scores and scores[prior] >= .90*scores[best]:
        return prior
    return best


def history(today):
    query = urlencode(dict(symbols=",".join(UNIVERSE), timeframe="1Day",
                           start=(today-dt.timedelta(days=410)).isoformat(),
                           end=(today-dt.timedelta(days=1)).isoformat()+"T23:59:59Z",
                           feed="iex", adjustment="all", limit=10000, sort="asc"))
    payload = get("https://data.alpaca.markets/v2/stocks/bars?"+query, True)
    require(not payload.get("next_page_token"))
    bars = payload["bars"]
    days = [r["t"] for r in bars["SPY"]]
    require(len(days) >= 200 and days == sorted(set(days)))
    dates = [dt.datetime.fromisoformat(t).astimezone(NY).date() for t in days]
    require(len(set(dates)) == len(days) and 1 <= (today-dates[-1]).days <= 5)
    h = {}
    for name in UNIVERSE:
        rows = bars[name]
        require([r["t"] for r in rows] == days)
        require(all(r["v"] > 0 and 0 < r["c"] < math.inf for r in rows))
        h[name] = [r["c"] for r in rows]
    return dates, h


def observe(db, now, dates, h):
    # A confirmed month change promotes only a signal stored before that open.
    last = dates[-1].isoformat()
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS preview(session TEXT PRIMARY KEY, observed INTEGER, symbol TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS monthly(month TEXT PRIMARY KEY, session TEXT, symbol TEXT)")
        for previous, current in zip(dates, dates[1:]):
            if previous.month != current.month:
                opening = dt.datetime.combine(current, dt.time(9,30), NY)
                db.execute("""INSERT OR IGNORE INTO monthly
                    SELECT ?,session,symbol FROM preview WHERE session=? AND observed<?""",
                    (current.isoformat()[:7], previous.isoformat(), opening.timestamp()))
        row = db.execute("SELECT symbol FROM monthly WHERE month=?",(last[:7],)).fetchone()
        symbol = select(h, row[0] if row else None)
        db.execute("INSERT OR IGNORE INTO preview VALUES(?,?,?)",(last, int(now.timestamp()), symbol))


def run(directory):
    import sqlite3
    from contextlib import closing
    while True:
        try:
            today = dt.datetime.now(NY).date()
            dates,h = history(today)
            now = dt.datetime.now(NY)
            require(now.date() == today)
            with closing(sqlite3.connect(directory / "s4-shadow.sqlite")) as db:
                observe(db, now, dates, h)
            print("S4 shadow coverage verified, private preview recorded", flush=True)
            time.sleep(3600)
        except Exception as exc:
            print("S4 shadow waiting "+type(exc).__name__, flush=True)
            time.sleep(900)
