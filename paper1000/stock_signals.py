"""Research-only stock signals. No broker order submission."""
from statistics import mean, pstdev
import math

SYMBOLS = ("AAPL", "NVDA", "MSFT", "TSLA", "AMZN", "AMD")

def decide(bars, strategy, holding=False, round_trip_cost=.003):
    """Input (minute epoch, close) pairs, completed regular-session bars only.
    Caller must validate session and execute no earlier than next observation.
    """
    if strategy not in ("S1", "S2"):
        raise ValueError("unknown strategy")
    if not math.isfinite(round_trip_cost) or round_trip_cost < 0:
        raise ValueError("invalid cost")
    if len(bars) < 61:
        return "hold"
    window = bars[-61:]
    if any(not math.isfinite(p) or p <= 0 for _, p in window):
        return "hold"
    if any(b[0]-a[0] != 60 for a,b in zip(window,window[1:])):
        return "hold"
    prices = [p for _,p in window]
    last = prices[-1]
    prior = prices[-21:-1]
    avg = mean(prior)
    slow = mean(prices[:-1])
    if strategy == "S1":
        if holding:
            return "sell" if last < avg else "hold"
        return "buy" if last > max(prior) and avg > slow and last/slow-1 > 2*round_trip_cost else "hold"
    if holding:
        return "sell" if last >= avg else "hold"
    return "buy" if avg-last > max(2*pstdev(prior), last*2*round_trip_cost) else "hold"
