"""Research quote normalization; no order routing."""
from decimal import Decimal
from datetime import datetime, timezone
import time

def quote(venue,symbol,bid,ask,bid_size,ask_size,received=None):
    b,a,bs,az=map(lambda x:Decimal(str(x)),(bid,ask,bid_size,ask_size))
    if not all(x.is_finite() for x in (b,a,bs,az)) or not (0<b<=a and bs>=0 and az>=0):
        raise ValueError("invalid quote")
    symbol=symbol.replace("/","-")
    if symbol in ("BTCUSDT","ETHUSDT"): symbol=symbol[:-4]+"-USDT"
    return dict(venue=venue,symbol=symbol,bid=b,ask=a,bid_size=bs,ask_size=az,received=time.monotonic() if received is None else received)

class CrossVenue:
    def __init__(self): self.quotes={}
    def reset(self,venue):
        self.quotes={k:v for k,v in self.quotes.items() if k[0]!=venue}
    def update(self,q): self.quotes[q["venue"],q["symbol"]]=q
    def spread(self,symbol,now=None,max_age=2):
        now=time.monotonic() if now is None else now
        rows=[q for q in self.quotes.values() if q["symbol"]==symbol and 0<=now-q["received"]<=max_age]
        pairs=[(b["bid"]-a["ask"],a,b) for a in rows for b in rows if a["venue"]!=b["venue"]]
        if not pairs:return None
        gap,a,b=max(pairs,key=lambda p:p[0])
        return dict(symbol=symbol,buy_venue=a["venue"],sell_venue=b["venue"],gross_spread=gap,
                    gross_bps=gap/a["ask"]*10000,displayed_size=min(a["ask_size"],b["bid_size"]))

def alpaca_quotes(messages):
    for m in messages:
        if m.get("T")!="q":continue
        yield quote("ALPACA_IEX",m["S"],m["bp"],m["ap"],m["bs"],m["as"])
