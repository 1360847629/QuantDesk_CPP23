"""Adaptive signals; no execution, funding or ledger mutations."""
from math import isfinite
from statistics import mean, pstdev

def signal(closes, position_open=False, stock=False):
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
    threshold = max(0.002 if stock else 0.003, 2*vol)
    if position_open:
        return ("exit", "trend_reversal") if price < avg and trend < -threshold else ("hold", "position_open")
    if vol > (0.015 if stock else 0.03):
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

"""Pure entry precheck. Not an atomic reservation or execution gateway."""
from dataclasses import dataclass

@dataclass(frozen=True)
class LedgerSnapshot:
    available_cash_cents: int
    strategy_net_pnl_cents: int
    daily_net_pnl_cents: int
    verified: bool = False

def check_entry(snapshot, notional_cents, estimated_cost_cents, *, fresh_quote=False):
    if not isinstance(snapshot, LedgerSnapshot) or snapshot.verified is not True:
        return False, "unverified_shared_ledger"
    if fresh_quote is not True:
        return False, "stale_quote"
    values = (snapshot.available_cash_cents, snapshot.strategy_net_pnl_cents,
              snapshot.daily_net_pnl_cents, notional_cents, estimated_cost_cents)
    if any(type(v) is not int for v in values):
        return False, "invalid_amount"
    if not 0 < notional_cents <= 2500 or estimated_cost_cents < 0:
        return False, "invalid_order_size"
    if snapshot.strategy_net_pnl_cents <= -2500:
        return False, "strategy_loss_stop"
    if snapshot.daily_net_pnl_cents <= -2000:
        return False, "daily_loss_stop"
    if notional_cents + estimated_cost_cents > snapshot.available_cash_cents:
        return False, "insufficient_cash"
    return True, "precheck_only"

# Snapshot must come from the original shared account, excluding the reserve.
# Caller must atomically revalidate and reserve funds before any simulated fill.
# Risk-reducing exits need a separate inventory-aware path.

"""Pure simulated fill accounting; no live orders or database initialization."""
from decimal import Decimal, ROUND_DOWN, ROUND_UP

def buy_fill(cash_cents, budget_cents, mark, fee_bps=10, slip_bps=5):
    if any(type(x) is not int for x in (cash_cents,budget_cents,fee_bps,slip_bps)):
        raise ValueError("integer cents and basis points required")
    if not 0 < budget_cents <= 2500 or cash_cents < 0 or not 0 <= fee_bps <= 10000 or not 0 <= slip_bps <= 10000:
        raise ValueError("invalid limits")
    mark = Decimal(str(mark))
    if not mark.is_finite() or mark <= 0:
        raise ValueError("invalid mark")
    price = mark * (1 + Decimal(slip_bps)/10000)
    quantity = (Decimal(budget_cents)/100/price).quantize(Decimal("0.00000001"), rounding=ROUND_DOWN)
    if quantity <= 0:
        raise ValueError("quantity below precision")
    notional = int((quantity*price*100).to_integral_value(rounding=ROUND_UP))
    fee = int((Decimal(notional)*fee_bps/10000).to_integral_value(rounding=ROUND_UP))
    if notional + fee > cash_cents:
        raise ValueError("insufficient cash including fees")
    return dict(quantity=str(quantity), price=str(price), notional_cents=notional,
                fee_cents=fee, remaining_cash_cents=cash_cents-notional-fee)

def sell_fill(quantity, inventory, basis_cents, mark, fee_bps=10, slip_bps=5):
    if any(type(x) is not int for x in (basis_cents,fee_bps,slip_bps)):
        raise ValueError("invalid integer inputs")
    if basis_cents < 0 or not 0 <= fee_bps <= 10000 or not 0 <= slip_bps < 10000:
        raise ValueError("invalid costs")
    quantity, inventory, mark = map(lambda x: Decimal(str(x)), (quantity, inventory, mark))
    if not all(x.is_finite() and x > 0 for x in (quantity, inventory, mark)):
        raise ValueError("invalid quantity or mark")
    if quantity > inventory or quantity != quantity.quantize(Decimal("0.00000001")):
        raise ValueError("invalid inventory or precision")
    price = mark * (1 - Decimal(slip_bps)/10000)
    gross = quantity * price * 100
    if gross > 2500:
        raise ValueError("order cap")
    proceeds = int(gross.to_integral_value(rounding=ROUND_DOWN))
    fee = int((Decimal(proceeds)*fee_bps/10000).to_integral_value(rounding=ROUND_UP))
    basis = int((Decimal(basis_cents)*quantity/inventory).to_integral_value(rounding=ROUND_DOWN))
    return dict(quantity=str(quantity), price=str(price), proceeds_cents=proceeds,
                fee_cents=fee, realized_cents=proceeds-fee-basis,
                remaining_basis_cents=basis_cents-basis,
                remaining_quantity=str(inventory-quantity))

"""Strategy loss gate; historical loss counters must come from the shared ledger."""
def entry_allowed(strategy_id, cumulative_losses, stopped_strategies):
    if not isinstance(strategy_id, str) or not strategy_id.strip():
        return False
    if strategy_id in stopped_strategies:
        return False
    loss = cumulative_losses.get(strategy_id)
    return type(loss) is int and 0 <= loss < 2500

def record_realized_loss(previous_loss_cents, realized_cents):
    if type(previous_loss_cents) is not int or previous_loss_cents < 0 or type(realized_cents) is not int:
        raise ValueError("invalid loss accounting")
    return previous_loss_cents + max(0, -realized_cents)

