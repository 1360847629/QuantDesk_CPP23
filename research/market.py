"""Read-only Coinbase daily bars and equal-dollar BTC/ETH replay."""
import json
import math
import statistics
import time
from datetime import datetime, timezone
from urllib.request import Request, urlopen

DAY = 86400


def candles(product, cutoff):
    url = f"https://api.exchange.coinbase.com/products/{product}/candles?granularity=86400"
    with urlopen(Request(url, headers={"User-Agent":"QuantDesk/2"}), timeout=10) as response:
        rows = json.loads(response.read(256000))
    result = {}
    for row in rows:
        stamp, opening, close = int(row[0]), float(row[3]), float(row[4])
        if stamp >= cutoff:
            continue
        if stamp % DAY or not all(math.isfinite(p) and p>0 for p in (opening,close)):
            raise ValueError("Invalid daily bar")
        result[stamp] = opening, close
    return result


def replay(days, window, threshold, fee, slip):
    if not (days==int(days) and 10<=days<=180 and window==int(window)
            and 5<=window<=60 and 0<threshold<=5 and 0<=fee<=500 and 0<=slip<=500):
        raise ValueError("Use 10–180 days, 5–60 lookback, 0 < z ≤ 5 and costs of 0–500 bp")
    days, window = int(days), int(window)
    cutoff = int(time.time())//DAY*DAY
    try:
        a = candles("BTC-USD",cutoff)
        b = candles("ETH-USD",cutoff)
        dates = sorted(a.keys() & b.keys())[-(days+window+1):]
        if len(dates)!=days+window+1 or dates[-1]-dates[0]!=(days+window)*DAY:
            raise ValueError("Incomplete series")
    except (IndexError,KeyError,TypeError,ValueError,OSError) as exc:
        raise OSError("Coinbase history unavailable or incomplete") from exc

    def date(stamp):
        return datetime.fromtimestamp(stamp,timezone.utc).date().isoformat()

    ratios = [math.log(a[t][1]/b[t][1]) for t in dates]
    equity = peak = 10000.
    line, ledger = [], []
    trades = 0
    costs = drawdown = 0.
    for i in range(window+1,len(dates)):
        sample = ratios[i-window-1:i-1]
        sd = statistics.stdev(sample)
        z = (ratios[i-1]-statistics.mean(sample))/sd if sd else 0.
        side = -1 if z>=threshold else 1 if z<=-threshold else 0
        t = dates[i]
        ao,ac = a[t]
        bo,bc = b[t]
        dollars = equity/2 if side else 0.
        gross = side*dollars*(ac/ao-bc/bo)
        cost = dollars*(2+ac/ao+bc/bo)*(fee+slip)/10000
        trades += int(side!=0)
        costs += cost
        equity += gross-cost
        if equity<=0:
            raise ValueError("Capital exhausted under these assumptions")
        peak = max(peak,equity)
        drawdown = max(drawdown,100*(1-equity/peak))
        line.append(equity)
        ledger.append([date(t),ao,ac,bo,bc,z,side,gross,cost,equity])
    return dict(source=f"Historical · Coinbase · {ledger[0][0]} to {ledger[-1][0]} UTC · hypothetical fills",
                metrics={"BTC close USD":ac,"ETH close USD":bc,"Prior close z":z,
                         "Trades":trades,"Costs USD":costs,"Equity USD":equity,
                         "Net return %":equity/100-100,"Max drawdown %":drawdown},
                line=line,axis="Net equity (USD) · $10,000 initial capital",ledger=ledger)
