"""Crypto-only V3.9.1 candidate. All prices used for signals are completed bars."""
from math import isfinite
from statistics import fmean
import adaptive

WINDOW = 181


def entry(bars, t, bid, ask, budget):
    if (t % 900 or len(bars) != WINDOW or budget < 100 or
            not 0 < bid <= ask <= bid*1.001 or
            not all(isfinite(x) and x > 0 for x in bars)):
        return None
    last = bars[-1]
    if abs(ask / last - 1) > .003:
        return None
    prior = bars[:-1]
    center = fmean(prior)
    # Enter after a pullback in a sustained rise, not on the first spike.
    trend = fmean(prior[-60:])/fmean(prior[:60])-1
    if (trend > .012 and last > center and last > max(prior[-5:])
            and last < max(prior[-60:])*.995 and last > min(prior[-15:])*1.004):
        key, target = "momentum", ask*1.02
    elif (trend >= -.003 and last < center*.985 and last > min(prior[-15:])*1.004
          and last > max(prior[-5:]) and last > center*.96):
        key, target = "mean_reversion", min(center,ask*1.02)
    else:
        return None
    # Require room for costs after price rounding on the actual proposed size.
    fill = adaptive.buy_fill(2500,budget,ask)
    basis = fill["notional_cents"]+fill["fee_cents"]
    q = fill["quantity"]
    exit_fill = adaptive.sell_fill(q,q,basis,target)
    if exit_fill["realized_cents"] < max(3, .008*basis):
        return None
    return key, target


def exit_due(p,t,bid):
    p["peak"] = max(p.get("peak",p["entry"]),bid)
    ratio = bid/p["entry"]
    return (ratio <= .99 or bid >= p.get("target",p["entry"]*1.02)
            or t-p["entered"] >= 6*3600
            or (p["peak"] >= p["entry"]*1.015 and bid <= p["peak"]*.994))
