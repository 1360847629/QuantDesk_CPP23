"""V3.5 research only. Public daily adjusted prices, no accounts or order APIs."""
import datetime as dt
import hashlib
import json
import math
import time
import urllib.request
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor

SYMBOLS = "SPY QQQ IWM XLK XLF XLE GLD TLT IEF".split()
START, CAP, DAILY, STOP = 1000., 25., 20., 25.
END = "2026-12-01"  # exclusive


def load(symbol):
    start, end = [int(dt.datetime.fromisoformat(d).replace(tzinfo=dt.timezone.utc).timestamp())
                  for d in ("2006-01-01", END)]
    for attempt in range(4):
        host = ("query1", "query2")[attempt % 2]
        url = (f"https://{host}.finance.yahoo.com/v8/finance/chart/{symbol}"
               f"?period1={start}&period2={end}&interval=1d&includeAdjustedClose=true")
        try:
            req = urllib.request.Request(url, headers={"User-Agent":"Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=35) as resp:
                obj = json.load(resp)["chart"]["result"][0]
            if obj["meta"]["symbol"] != symbol or obj["meta"]["currency"] != "USD":
                raise ValueError("unexpected instrument")
            bars = {}
            for ts, p in zip(obj["timestamp"], obj["indicators"]["adjclose"][0]["adjclose"], strict=True):
                d = dt.datetime.fromtimestamp(ts,dt.timezone.utc).date().isoformat()
                if d in bars or not start <= ts < end or not (p and math.isfinite(p) and p > 0):
                    raise ValueError(f"invalid adjusted close {symbol} {d}")
                bars[d] = p
            if len(bars) < 5200 or min(bars) > "2006-01-05" or max(bars) != "2026-11-30":
                raise ValueError(f"truncated {symbol} {len(bars)} {max(bars)}")
            return bars
        except (OSError, KeyError, ValueError, TypeError):
            if attempt == 3:
                raise
            time.sleep(2**attempt)


def features(prices, i):
    if i < 252:
        raise ValueError("warm-up required")
    p = prices[i-252:i+1]
    returns = p[1:]/p[:-1]-1
    momentum = [p[-1]/p[-1-k]-1 for k in (21,63,126,252)]
    vol = np.maximum(returns[-63:].std(axis=0)*np.sqrt(252),.01)
    trend = p[-1]/p[-200:].mean(axis=0)-1
    rank = momentum[2]/vol
    return np.column_stack([*momentum,vol,trend,rank,np.full(len(vol),trend[0])])


def choose(x, prediction, hurdle):
    # Equity ETFs require a positive SPY trend. Defensive ETFs compete independently.
    allowed = (x[:,5]>0) & (x[:,2]>0)
    if x[0,5] <= 0:
        allowed[:6] = False
    if not allowed.any():
        return None
    j = int(np.argmax(np.where(allowed,x[:,6],-np.inf)))
    # Momentum baseline uses a simple monthly extrapolation of trailing six months.
    edge = x[j,2]/6 if prediction is None else prediction[j]
    if edge <= hurdle + .002:
        return None
    return j, min(CAP, CAP*.15/x[j,4])


def decisions(dates, prices):
    months = [i for i in range(252,len(dates)-1) if dates[i][:7] != dates[i+1][:7]]
    train, labels, pending = [], [], []
    out = []
    for i,k in zip(months,months[1:]):
        # Label ends at k+1. Only add when fully observable before a later decision.
        while pending and pending[0][0] < i:
            _, old_x, old_y = pending.pop(0)
            train.append(old_x)
            labels.append(old_y)
        x = features(prices,i)
        if dates[i+1] >= "2013-01-01":
            if not train or len(train)<48:
                raise ValueError("insufficient training")
            model = HistGradientBoostingRegressor(max_iter=50,max_leaf_nodes=7,
                learning_rate=.05,l2_regularization=1,early_stopping=False,random_state=42)
            model.fit(np.vstack(train),np.concatenate(labels))
            out.append((i+1,k+1,x,model.predict(x)))
        pending.append((k+1,x,prices[k+1]/prices[i+1]-1))
    return out


def replay(prices, rows, mode, cost):
    fee, slip = cost*.001, cost*.0005
    hurdle = (1+slip)*(1+fee)/((1-slip)*(1-fee))-1
    cash = peak = previous = START
    dd = fees = slippage = 0.
    trades = wins = 0
    stopped = ""
    if mode == "spy":
        rows = [(rows[0][0],rows[-1][1],None,None)]
    for entry,exit_,x,pred in rows:
        if stopped == "cumulative":
            break
        if stopped == "daily":
            stopped = ""
            continue
        pick = (0,CAP) if mode == "spy" else choose(x,pred if mode=="ml" else None,hurdle)
        if pick is None:
            continue
        j, budget = pick
        before = cash
        buy = prices[entry,j]*(1+slip)
        qty = budget/((1+fee)*buy)
        cash -= budget
        fees += qty*buy*fee
        slippage += qty*prices[entry,j]*slip
        for t in range(entry,exit_+1):
            mark = prices[t,j]
            equity = cash+qty*mark
            if t == exit_ or equity <= START-STOP or equity <= previous-DAILY:
                sale = qty*mark*(1-slip)
                fees += sale*fee
                slippage += qty*mark*slip
                cash += sale*(1-fee)
                equity = cash
                trades += 1
                wins += int(cash>before)
                if equity <= START-STOP:
                    stopped = "cumulative"
                elif equity <= previous-DAILY:
                    stopped = "daily"
            peak = max(peak,equity)
            dd = max(dd,1-equity/peak)
            previous = equity
            if stopped:
                break
    return dict(pnl=float(cash-START),fees=float(fees),slippage=float(slippage),
                drawdown_pct=float(100*dd),trades=trades,wins=wins,stop=stopped)


def dataset():
    data = {}
    for a in SYMBOLS:
        data[a] = load(a)
        print("DATA",a,len(data[a]),hashlib.sha256(json.dumps(data[a],sort_keys=True).encode()).hexdigest())
        time.sleep(.4)
    dates = sorted(set.intersection(*(set(v) for v in data.values())))
    if len(dates) < .995*max(map(len,data.values())):
        raise ValueError("insufficient aligned history")
    prices = np.array([[data[a][d] for a in SYMBOLS] for d in dates])
    return dates, prices


def main():
    dates, prices = dataset()
    rows = decisions(dates, prices)
    for split,lo,hi in [("development","2013","2020"),("holdout","2020","2027")]:
        sample = [r for r in rows if lo<=dates[r[0]][:4]<hi and dates[r[1]][:4]<hi]
        print("WINDOW",split,dates[sample[0][0]],dates[sample[-1][1]],len(sample))
        for m in (1,2):
            for mode in ("momentum","ml","spy"):
                print("RESULT",split,mode,m,json.dumps(replay(prices,sample,mode,m),allow_nan=False))


if __name__ == "__main__":
    main()
