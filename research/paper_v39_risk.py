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
