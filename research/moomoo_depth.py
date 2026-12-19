"""Read-only Moomoo REST client. No public routes or automatic polling."""
import os
import base64
import hashlib
import json
import re
import time
import uuid
import urllib.request
from cryptography.hazmat.primitives.serialization import load_der_private_key, load_pem_private_key
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def order_book(symbol, depth=60):
    if not re.fullmatch(r"US\.[A-Z][A-Z0-9.\-]{0,14}", symbol):
        raise ValueError("Invalid US symbol")
    if type(depth) is not int or not 1 <= depth <= 60:
        raise ValueError("Invalid depth")
    raw = os.environ["MOOMOO_PRIVATE_KEY"].strip().replace("\\n", "\n")
    key = load_pem_private_key(raw.encode(), None) if raw.startswith("-----BEGIN") else load_der_private_key(base64.b64decode(raw, validate=True), None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError("Expected Ed25519 key")
    path = "/api/v1.0/quote/order-book"
    body = json.dumps({"code": symbol, "num": depth}).encode()
    ts = str(int(time.time()*1000))
    message = "\n".join([ts, "POST", path, "", hashlib.sha256(body).hexdigest()])
    headers = {"X-Api-Key": os.environ["MOOMOO_APP_KEY"].strip(),
               "X-Timestamp": ts, "X-Nonce": uuid.uuid4().hex,
               "Authorization": base64.b64encode(key.sign(message.encode())).decode(),
               "Content-Type": "application/json"}
    req = urllib.request.Request("https://webapi.moomoo.com"+path, data=body, headers=headers, method="POST")
    start = time.monotonic()
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=15) as response:
        raw_response = response.read(1000001)
    if len(raw_response)>1000000:
        raise ValueError("Response too large")
    result = json.loads(raw_response)
    if not isinstance(result, dict) or result.get("ret_code") != 0:
        raise ValueError("Provider response not successful")
    data = result.get("data")
    if not isinstance(data, list) or len(data) != 1 or not isinstance(data[0], dict):
        raise ValueError("Expected one order book snapshot")
    if data[0].get("code") != symbol:
        raise ValueError("Unexpected snapshot symbol")
    return {"symbol": symbol, "request_ms": round((time.monotonic()-start)*1000),
            "received_unix": time.time(), "freshness_verified": False,
            "snapshot": data[0]}

def book_metrics(snapshot, now=None, max_age=30):
    """Calculate per-book metrics without combining different venues."""
    import math
    now = time.time() if now is None else now
    books = snapshot.get("books")
    if not isinstance(books, list):
        raise ValueError("Missing books")
    output = []
    for book in books:
        def levels(side):
            rows = book.get(side)
            if not isinstance(rows, list):
                raise ValueError("Invalid book side")
            pairs = [(float(x["price"]), float(x["volume"])) for x in rows]
            if any(not math.isfinite(p) or not math.isfinite(v) or p <= 0 or v < 0 for p,v in pairs):
                raise ValueError("Invalid price or volume")
            return pairs
        bids, asks = levels("bid_list"), levels("ask_list")
        bid = max((p for p,v in bids), default=None)
        ask = min((p for p,v in asks), default=None)
        bv, av = sum(v for p,v in bids), sum(v for p,v in asks)
        ts = book.get("exchange_data_time_ms")
        age = now - ts/1000 if isinstance(ts, int) and ts > 0 else None
        valid = bid is not None and ask is not None and ask >= bid
        mid = (bid+ask)/2 if valid else None
        spread = ask-bid if valid else None
        output.append({"exchange": book.get("exchange"), "bid_levels": len(bids),
                       "ask_levels": len(asks), "best_bid": bid, "best_ask": ask,
                       "mid_price": mid, "spread": spread,
                       "spread_bps": spread/mid*10000 if mid else None,
                       "volume_imbalance": (bv-av)/(bv+av) if bids and asks and bv+av else None,
                       "exchange_data_time_ms": ts, "data_age_seconds": age,
                       "timestamp_status": "unknown" if age is None or age < 0 else ("recent" if age <= max_age else "stale"),
                       "multi_level": len(bids)>1 and len(asks)>1})
    return output

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("symbol")
    parser.add_argument("--analytics", action="store_true", help="Print private snapshot analytics")
    args = parser.parse_args()
    try:
        result = order_book(args.symbol)
        summary = {k:v for k,v in result.items() if k != "snapshot"}
        if args.analytics:
            summary["books"] = book_metrics(result["snapshot"])
        print(json.dumps(summary))
    except Exception as exc:
        print("Order book check failed:", type(exc).__name__)
        raise SystemExit(1)
