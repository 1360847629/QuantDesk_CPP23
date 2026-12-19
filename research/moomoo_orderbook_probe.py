"""Local private probe; requires running authenticated OpenD and moomoo-api.
No quotes, credentials or account identifiers are printed or published.
"""
import json
import math
import time

def validate(data):
    counts = {}
    for side in ("Bid", "Ask"):
        levels = data[side]
        if not isinstance(levels, list):
            raise ValueError("invalid levels")
        for level in levels:
            price, size = float(level[0]), float(level[1])
            if not math.isfinite(price) or not math.isfinite(size) or price <= 0 or size < 0:
                raise ValueError("invalid price or size")
        counts[side.lower()+"_levels"] = len(levels)
    counts["multiple_levels"] = min(counts.values()) >= 2
    counts["provider_timestamps_present"] = all(
        bool(data.get("svr_recv_time_"+side)) and not str(data.get("svr_recv_time_"+side)).startswith("1970")
        for side in ("bid","ask"))
    counts["real_time_verified"] = False
    return counts

def main():
    from moomoo import OpenQuoteContext, SubType, RET_OK
    ctx = OpenQuoteContext(host="127.0.0.1", port=11111)
    try:
        codes = ["US.AAPL", "US.NVDA"]
        ret, _ = ctx.subscribe(codes, [SubType.ORDER_BOOK], subscribe_push=False)
        if ret != RET_OK:
            print("Order book subscription rejected")
            return 1
        ok = True
        for code in codes:
            start = time.monotonic()
            ret, data = ctx.get_order_book(code, num=10)
            if ret != RET_OK:
                print(json.dumps({"symbol":code,"request_success":False}))
                ok = False
                continue
            result = validate(data)
            result.update(symbol=code, request_success=True, request_ms=round((time.monotonic()-start)*1000))
            print(json.dumps(result))
            ok = ok and result["multiple_levels"]
        return 0 if ok else 1
    finally:
        ctx.close()

if __name__ == "__main__":
    raise SystemExit(main())
