"""Read-only preflight; never submits orders."""
from controls import request, dec, daily_signals

CAPITAL = 1000
RESERVE = 99000
MAX_ORDER = 200
MAX_SYMBOL = 300
DAILY_STOP = 20
TOTAL_STOP = 50

def preview():
    account = request("/v2/account")
    positions = request("/v2/positions")
    orders = request("/v2/orders?status=open&limit=500")
    clock = request("/v2/clock")
    if account["status"] != "ACTIVE" or account["currency"] != "USD" or account.get("trading_blocked"):
        raise ValueError("Account unavailable")
    if positions or orders or dec(account["cash"]) != CAPITAL + RESERVE or dec(account["equity"]) != CAPITAL + RESERVE:
        raise ValueError("Initial account is not clean; manual review required")
    date, signals = daily_signals()
    print("Paper account preflight passed")
    print("Planned capital:", CAPITAL, "Reserve:", RESERVE)
    print("Market open:", clock["is_open"], "Next open:", clock["next_open"])
    print("Signal date:", date)
    for signal in signals:
        print(*signal, sep=" | ")
    print("Preview only; no orders submitted. Limits not yet enforced by execution.")

if __name__ == "__main__":
    preview()
