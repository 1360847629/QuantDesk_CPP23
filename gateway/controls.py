"""Private paper workstation. No scheduled execution or live broker endpoint."""
import http.client
import json
import math
import os
import statistics
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from urllib.parse import urlencode
from uuid import UUID
from zoneinfo import ZoneInfo

SYMBOLS = ("SPY","QQQ","AAPL","MSFT","TLT")
PAPER = "paper-api.alpaca.markets"
DATA = "data.alpaca.markets"


def dec(value):
    result = Decimal(str(value))
    if not result.is_finite():
        raise ValueError("Invalid amount")
    return result


def stamp(value):
    return datetime.fromisoformat(value.replace("Z","+00:00")).timestamp()


def request(path, *, market=False, method="GET", payload=None):
    if market and method!="GET":
        raise ValueError("Read only")
    headers={"APCA-API-KEY-ID":os.environ["QD_PAPER_KEY_ID"].strip(),
             "APCA-API-SECRET-KEY":os.environ["QD_PAPER_SECRET_KEY"].strip(),
             "Content-Type":"application/json"}
    conn=http.client.HTTPSConnection(DATA if market else PAPER,timeout=8)
    try:
        conn.request(method,path,json.dumps(payload) if payload else None,headers)
        r=conn.getresponse()
        if r.status not in (200,201,204):
            raise ValueError("Paper service unavailable")
        return None if r.status==204 else json.loads(r.read())
    finally:
        conn.close()


def quotes():
    return request("/v2/stocks/quotes/latest?feed=iex&symbols="+",".join(SYMBOLS),market=True)["quotes"]


def performance(history):
    series=[dec(v) for v in history["equity"] if v is not None]
    while series and series[0]==0:
        series.pop(0)
    if len(series)<2 or min(series)<=0:
        raise ValueError("Insufficient history")
    peak=series[0]
    worst=Decimal(0)
    changes=[]
    for a,b in zip(series,series[1:]):
        peak=max(peak,b)
        worst=min(worst,b/peak-1)
        changes.append(float(b/a-1))
    sd=statistics.stdev(changes) if len(changes)>1 else 0
    return len(series),float(worst)*100,statistics.mean(changes)*math.sqrt(252)/sd if sd else None


def signals(bars):
    series={k:{row["t"][:10]:float(row["c"]) for row in bars[k]} for k in SYMBOLS}
    days=sorted(set.intersection(*(set(s) for s in series.values())))
    if len(days)<22:
        raise ValueError("Insufficient history")
    prices={k:[s[d] for d in days[-22:]] for k,s in series.items()}
    def z(v):
        base=v[-21:-1]
        sd=statistics.stdev(base)
        return (v[-1]-statistics.mean(base))/sd if sd else 0
    result=[]
    for k,v in prices.items():
        trend=v[-1]/v[-21]-1
        rev=z(v)
        result.extend([(k,"Momentum",f"{100*trend:+.2f}%","Long" if trend>0 else "Flat"),
                       (k,"Mean reversion",f"{rev:+.2f} σ","Long" if rev<-1 else "Exit" if rev>1 else "Hold")])
    spread=z([math.log(a/b) for a,b in zip(prices["SPY"],prices["QQQ"])])
    result.append(("SPY / QQQ","Log spread",f"{spread:+.2f} σ",
                   "Favor QQQ" if spread>1 else "Favor SPY" if spread<-1 else "Neutral"))
    return days[-1],result


def daily_signals():
    today=datetime.now(ZoneInfo("America/New_York")).date()
    args=dict(feed="iex",symbols=",".join(SYMBOLS),timeframe="1Day",adjustment="split",
              start=str(today-timedelta(days=90)),end=str(today)+"T00:00:00Z",limit=1000)
    data=request("/v2/stocks/bars?"+urlencode(args),market=True)
    if data.get("next_page_token"):
        raise ValueError("Incomplete data")
    return signals(data["bars"])


def exposure(positions,orders):
    gross=sum((abs(dec(p["market_value"])) for p in positions),Decimal(0))
    reserved=Decimal(0)
    for o in orders:
        if o["side"]=="buy":
            if o["type"]!="limit" or o.get("order_class") not in ("","simple",None):
                raise ValueError("Unsupported working order")
            left=dec(o["qty"])-dec(o["filled_qty"])
            price=dec(o["limit_price"])
            if left<0 or price<=0:
                raise ValueError("Invalid working order")
            reserved+=left*price
    return gross,reserved


def plan(action,symbol,side,qty,limit,oid="",*,read=request):
    """Fresh preflight for each request. Reject ambiguity, never retry writes."""
    if action not in ("new","replace","cancel"):
        raise ValueError("Unknown action")
    if action!="new":
        oid=str(UUID(oid))
        old=read("/v2/orders/"+oid)
        if old["symbol"] not in SYMBOLS or old["status"] not in ("new","accepted","partially_filled"):
            raise ValueError("Order is not editable")
        if action=="cancel":
            return "DELETE","/v2/orders/"+oid,None
        if old["type"]!="limit" or dec(old["filled_qty"])!=0:
            raise ValueError("Only unfilled limits can be changed")
        symbol,side=old["symbol"],old["side"]
    if symbol not in SYMBOLS or side not in ("buy","sell"):
        raise ValueError("Unsupported ticket")
    q,p=dec(qty),dec(limit)
    if not (1<=q<=1000 and q==int(q) and 1<=p<=1000 and p==p.quantize(Decimal(".01"))):
        raise ValueError("Use whole shares and a USD limit rounded to cents")
    account=read("/v2/account")
    if account["currency"]!="USD" or account["status"]!="ACTIVE" or account.get("trading_blocked"):
        raise ValueError("Account unavailable")
    pending=read("/v2/orders?status=open&limit=500")
    if len(pending)>=500:
        raise ValueError("Open order snapshot incomplete")
    if action=="replace":
        matching=[o for o in pending if o["id"]==oid]
        if len(matching)!=1 or dec(matching[0]["filled_qty"])!=0:
            raise ValueError("Order changed")
        pending=[o for o in pending if o["id"]!=oid]
    positions=read("/v2/positions")
    quote=read("/v2/stocks/quotes/latest?feed=iex&symbols="+symbol,market=True)["quotes"][symbol]
    bid,ask=dec(quote["bp"]),dec(quote["ap"])
    if not (0<=time.time()-stamp(quote["t"])<=30 and 0<bid<=ask):
        raise ValueError("Missing, stale or invalid quote")
    if max(p,ask)*q>1000:
        raise ValueError("Order exceeds $1,000")
    if any(o["symbol"]==symbol for o in pending):
        raise ValueError("Another order is working for this symbol")
    if side=="buy":
        gross,reserved=exposure(positions,pending)
        if dec(account["last_equity"])-dec(account["equity"])>=100:
            raise ValueError("Daily loss stop")
        if gross+reserved+q*max(p,ask)>5000:
            raise ValueError("Exposure cap")
        if dec(account["cash"])-reserved-q*p<95000:
            raise ValueError("Cash reserve")
    elif sum(dec(x["qty"]) for x in positions if x["symbol"]==symbol)<q:
        raise ValueError("Insufficient holdings")
    body=dict(qty=str(int(q)),limit_price=f"{p:.2f}")
    if action=="replace":
        return "PATCH","/v2/orders/"+oid,body
    return "POST","/v2/orders",dict(body,symbol=symbol,side=side,type="limit",time_in_force="day")


def execute(ticket,client_id,*,enabled=False,read=request,write=request):
    """Manual adapter only. No dashboard or automated caller enables it."""
    if not enabled:
        raise PermissionError("Paper submissions disabled")
    method,path,body=plan(**ticket,read=read)
    if body is not None:
        body["client_order_id"]=str(UUID(client_id))
    return write(path,method=method,payload=body)
