"""Long-only daily equity decisions. Histories end at the completed prior session."""
from statistics import fmean
from stock_bars import STOCKS, MARKET

TREND = "equity_momentum"
DIP = "equity_pullback"
RULES = (TREND,DIP)


def regime(closes):
    market = closes[MARKET]
    return len(market)>=200 and market[-1]>fmean(market[-200:])


def candidates(closes, rule):
    if rule not in RULES:
        raise ValueError("Unknown stock rule")
    if not regime(closes):
        return []
    rank = {}
    for symbol in STOCKS:
        p = closes[symbol]
        if len(p)<100 or p[-1]<=fmean(p[-100:]):
            continue
        if rule==TREND:
            # Skip the most recent week when ranking quarterly momentum.
            momentum = p[-6]/p[-64]-1
            if momentum>0 and p[-1]>fmean(p[-20:]):
                rank[symbol]=momentum
        else:
            decline = 1-p[-1]/p[-4]
            if decline>=.04 and p[-1]<p[-2]<p[-3]:
                rank[symbol]=decline
    return sorted(rank,key=rank.get,reverse=True)


def exit_reason(closes, rule, position, index):
    p = closes[position["symbol"]]
    age = index-position["index"]
    if p[-1]<=position["entry"]*.95:
        return "stop"
    if not regime(closes):
        return "market"
    if rule==TREND:
        if p[-1]<fmean(p[-20:]):
            return "trend"
        return "timeout" if age>=20 else None
    if rule!=DIP:
        raise ValueError("Unknown stock rule")
    if p[-1]>=fmean(p[-5:]):
        return "rebound"
    return "timeout" if age>=5 else None
