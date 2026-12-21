"""Binance.US depth adapter for native transport; no trading."""
import json
import urllib.request
from decimal import Decimal

class Depth:
    def __init__(self):
        self.reset()
    def reset(self):
        self.seq=None
        self.bids={}
        self.asks={}
    def levels(self,side,rows):
        for p,q in rows:
            p,q=Decimal(p),Decimal(q)
            if not p.is_finite() or not q.is_finite() or p<=0 or q<0:
                raise ValueError("invalid depth")
            if q: side[p]=q
            else: side.pop(p,None)
    def snapshot(self,msg):
        self.reset()
        self.levels(self.bids,msg["bids"])
        self.levels(self.asks,msg["asks"])
        self.seq=int(msg["lastUpdateId"])
    def apply(self,msg):
        if self.seq is None: return None
        first,last=int(msg["U"]),int(msg["u"])
        if last<=self.seq: return None
        if first>self.seq+1 or first>last:
            self.reset()
            raise ValueError("sequence gap")
        self.levels(self.bids,msg["b"])
        self.levels(self.asks,msg["a"])
        self.seq=last
        bid,ask=max(self.bids),min(self.asks)
        if bid>=ask:
            self.reset()
            raise ValueError("crossed book")
        return dict(venue="BINANCEUS",symbol=msg["s"],bid=str(bid),ask=str(ask),
                    bid_size=str(self.bids[bid]),ask_size=str(self.asks[ask]),sequence=self.seq)

def snapshot(symbol):
    if symbol not in ("BTCUSDT","ETHUSDT"): raise ValueError("symbol")
    with urllib.request.urlopen("https://api.binance.us/api/v3/depth?symbol="+symbol+"&limit=1000",timeout=8) as r:
        return json.load(r)

if __name__=="__main__":
    import sys
    books={}
    for line in sys.stdin:
        symbol=None
        try:
            venue,payload=line.strip().split(" ",1)
            if venue=="RESET":
                books.clear()
                continue
            if venue!="binanceus": continue
            msg=json.loads(payload)
            if msg.get("e")!="depthUpdate": continue
            symbol=msg["s"]
            if symbol not in ("BTCUSDT","ETHUSDT"): continue
            book=books.setdefault(symbol,Depth())
            if book.seq is None: book.snapshot(snapshot(symbol))
            event=book.apply(msg)
            if event: print(json.dumps(event),flush=True)
        except (ValueError,KeyError,TypeError,ArithmeticError,OSError) as e:
            if symbol in books: books[symbol].reset()
            print("depth invalidated: "+type(e).__name__,file=sys.stderr,flush=True)
