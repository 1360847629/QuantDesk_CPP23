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
