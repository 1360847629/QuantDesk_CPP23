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
