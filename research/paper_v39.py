"""Research-only signals; no execution, funding or ledger mutations."""
from math import isfinite
from statistics import mean, pstdev

def signal(closes, position_open=False):
    """Use completed bars only; execute no earlier than next observation."""
    if len(closes) < 61 or any(not isfinite(x) or x <= 0 for x in closes[-61:]):
        return "hold", "invalid_or_insufficient_data"
    history = closes[-61:-1]
    price = closes[-1]
    avg = mean(history[-20:])
    sigma = pstdev(history[-20:])
    returns = [b/a-1 for a,b in zip(history,history[1:])]
    vol = pstdev(returns)
    trend = mean(history[-10:])/mean(history)-1
    threshold = max(0.003, 2*vol)
    if position_open:
        return ("exit", "trend_reversal") if price < avg and trend < -threshold else ("hold", "position_open")
    if vol > 0.03:
        return "hold", "volatile"
    if trend > threshold and price > max(history[-20:])*(1+max(0.001,vol/2)):
        return "entry_candidate", "momentum"
    if abs(trend) <= threshold and sigma > 0 and avg-price > max(2*sigma,avg*0.001):
        return "entry_candidate", "mean_reversion"
    return "hold", "no_signal"

# Candidates are not orders. A persistent shared-ledger risk gateway must
# validate capital, fees, exposure, freshness and cumulative strategy losses.
MAX_ORDER_CENTS = 2500
MAX_STRATEGY_LOSS_CENTS = 2500
ORIGINAL_SHARED_CAPITAL_CENTS = 100000
PROTECTED_RESERVE_CENTS = 9900000
