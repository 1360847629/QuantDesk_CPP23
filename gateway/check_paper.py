"""Manual account check only. No order endpoints, redirects, files or workers."""
import http.client
import json
import os
import ssl
from decimal import Decimal, InvalidOperation


def check():
    headers = {
        "APCA-API-KEY-ID": os.environ.get("QD_PAPER_KEY_ID", "").strip(),
        "APCA-API-SECRET-KEY": os.environ.get("QD_PAPER_SECRET_KEY", "").strip(),
    }
    if not all(headers.values()):
        raise SystemExit("Missing Codespaces secrets. Set both paper keys and restart.")
    def fetch(path):
        conn = http.client.HTTPSConnection("paper-api.alpaca.markets", timeout=12,
                                           context=ssl.create_default_context())
        try:
            conn.request("GET", path, headers=headers)
            response = conn.getresponse()
            if response.status != 200:
                raise SystemExit(f"Paper API HTTP {response.status}. Check credentials and access.")
            return json.loads(response.read())
        finally:
            conn.close()

    account = fetch("/v2/account")
    positions = fetch("/v2/positions")
    if account["currency"] != "USD" or not isinstance(positions, list):
        raise ValueError()
    cash, equity = (Decimal(account[k]) for k in ("cash","equity"))
    if not (cash.is_finite() and equity.is_finite()):
        raise ValueError()
    print("Paper API connected | GET only")
    print(f"Virtual cash USD {cash:,.2f} | Equity USD {equity:,.2f}")
    print(f"Open positions: {len(positions)}")
    for pos in positions:
        symbol = pos["symbol"]
        if symbol.isascii() and symbol.isalnum():
            print(symbol, Decimal(pos["qty"]))


if __name__ == "__main__":
    try:
        check()
    except (OSError, http.client.HTTPException, KeyError, TypeError, ValueError, InvalidOperation):
        raise SystemExit("Paper check failed. Check network and API response.") from None
