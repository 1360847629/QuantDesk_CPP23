"""Kraken v2 book adapter. Consume native transport output; research only."""
import json
import zlib
from decimal import Decimal

class KrakenBooks:
    def __init__(self):
        self.books={}
    def reset(self):
        self.books.clear()
    @staticmethod
    def digits(x):
        return format(x,"f").replace(".","").lstrip("0")
    def apply(self,msg):
        if msg.get("channel")!="book" or msg.get("type") not in ("snapshot","update"):
            return []
        out=[]
        for item in msg.get("data",[]):
            symbol=item.get("symbol")
            if symbol not in ("BTC/USD","ETH/USD"): continue
            try:
                if msg["type"]=="snapshot": book={"bids":{},"asks":{}}
                elif symbol in self.books: book={s:v.copy() for s,v in self.books[symbol].items()}
                else: continue
                for side in ("bids","asks"):
                    for level in item.get(side,[]):
                        p,q=Decimal(level["price"]),Decimal(level["qty"])
                        if not p.is_finite() or not q.is_finite() or p<=0 or q<0: raise ValueError()
                        if q: book[side][p]=q
                        else: book[side].pop(p,None)
                    book[side]=dict(sorted(book[side].items(),reverse=side=="bids")[:10])
                payload="".join(self.digits(p)+self.digits(q) for side in ("asks","bids") for p,q in book[side].items())
                if zlib.crc32(payload.encode())!=int(item["checksum"]): raise ValueError("checksum")
                bid,ask=max(book["bids"]),min(book["asks"])
                if bid>=ask: raise ValueError("crossed")
                self.books[symbol]=book
                out.append(dict(venue="KRAKEN",symbol=symbol,bid=str(bid),ask=str(ask),checksum_verified=True))
            except (ValueError,KeyError,TypeError,ArithmeticError):
                self.books.pop(symbol,None)
        return out

if __name__=="__main__":
    import sys
    books=KrakenBooks()
    for line in sys.stdin:
        try:
            venue,payload=line.strip().split(" ",1)
            if venue=="RESET": books.reset()
            elif venue=="kraken":
                for event in books.apply(json.loads(payload,parse_float=Decimal)):
                    print(json.dumps(event),flush=True)
        except (ValueError,TypeError): books.reset()
