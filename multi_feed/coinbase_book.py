"""Consume native_ws coinbase stdout. Research only; no execution."""
import json
from decimal import Decimal, InvalidOperation

class Books:
    def __init__(self):
        self.books = {}
    def reset(self):
        self.books.clear()
    def apply(self, msg):
        kind = msg.get("type")
        symbol = msg.get("product_id")
        if kind not in ("snapshot", "l2update") or symbol not in ("BTC-USD","ETH-USD"):
            return None
        try:
            if kind == "snapshot":
                book = {"buy": {}, "sell": {}}
                changes = [(side,p,q) for side,field in (("buy","bids"),("sell","asks")) for p,q in msg[field]]
            else:
                if symbol not in self.books:
                    return None
                book = {side: levels.copy() for side,levels in self.books[symbol].items()}
                changes = msg["changes"]
            for side,p,q in changes:
                p,q=Decimal(p),Decimal(q)
                if side not in book or not p.is_finite() or not q.is_finite() or p<=0 or q<0:
                    raise ValueError("invalid level")
                if q: book[side][p]=q
                else: book[side].pop(p,None)
            bid,ask=max(book["buy"]),min(book["sell"])
            if bid>=ask: raise ValueError("crossed book")
            self.books[symbol]=book
            return {"venue":"COINBASE","symbol":symbol,"bid":str(bid),"ask":str(ask),
                    "bid_size":str(book["buy"][bid]),"ask_size":str(book["sell"][ask]),
                    "sequence_verified":False}
        except (ValueError,KeyError,TypeError,InvalidOperation):
            self.books.pop(symbol,None)
            return None

if __name__=="__main__":
    import sys
    books=Books()
    for line in sys.stdin:
        try:
            venue,payload=line.strip().split(" ",1)
            if venue=="RESET": books.reset()
            elif venue=="coinbase":
                result=books.apply(json.loads(payload))
                if result: print(json.dumps(result),flush=True)
        except (ValueError,TypeError):
            books.reset()
