"""Research gateway: no orders or database writes."""
from research.paper_v39 import signal
from research.paper_v39_risk import check_entry
from research.paper_v39_loss import entry_allowed

def evaluate_entry(closes, snapshot, strategy_id, cumulative_losses,
                   stopped_strategies, notional_cents, estimated_cost_cents,
                   *, fresh_quote=False, position_open=False):
    action, reason = signal(closes, position_open)
    if action != "entry_candidate":
        return False, reason
    if not entry_allowed(strategy_id, cumulative_losses, stopped_strategies):
        return False, "strategy_loss_gate"
    allowed, reason = check_entry(snapshot, notional_cents,
                                  estimated_cost_cents, fresh_quote=fresh_quote)
    return allowed, reason
