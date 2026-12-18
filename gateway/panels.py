"""Read-only views for the private dashboard."""
from html import escape
from urllib.parse import parse_qs
import http.client
import time
import controls as c

ERRORS=(OSError,http.client.HTTPException,ValueError,ArithmeticError,KeyError,TypeError,AttributeError,IndexError)


def section(fn):
    try:
        return fn()
    except ERRORS:
        return "<p>Unavailable · check feed access or retry later.</p>"


def research(positions,account,table,money):
    def risk():
        working=c.request("/v2/orders?status=open&limit=500")
        if len(working)>=500:
            raise ValueError()
        gross,reserve=c.exposure(positions,working)
        room=min(5000-gross-reserve,c.dec(account["cash"])-95000-reserve)
        loss=c.dec(account["last_equity"])-c.dec(account["equity"])
        return table(["Gross","Reserved buys","Buy headroom","Loss budget left","Working orders"],
            [(money(gross),money(reserve),money(max(0,room) if loss<100 else 0),
              money(min(100,max(0,100-loss))),len(working))],"")

    def stats():
        hist=c.request("/v2/account/portfolio/history?period=1Y&timeframe=1D")
        count=sum(1 for v in hist["equity"] if v is not None and c.dec(v)>0)
        if count<2:
            return (f"<p>Daily equity observations above zero · {count}. Drawdown needs at least two. "
                    "Sharpe needs at least three with variation in returns.</p>")
        n,dd,sharpe=c.performance(hist)
        return table(["Daily observations","Max drawdown","Annualized Sharpe"],
                     [(n,f"{dd:.2f}%","—" if sharpe is None else f"{sharpe:.2f}")],"")
    def ideas():
        date,rows=c.daily_signals()
        return f"<p>Through {escape(date)} · Split-adjusted IEX closes · no execution</p>"+table(
            ["Instrument","Rule","20 sessions","Signal"],rows,"No signals")
    return ('<h2>Risk limits</h2>'+section(risk)+
        '<p>Long only · $1,000 per order · $5,000 gross cap · $95,000 cash floor · $100 daily stop</p>'
        '<h2>Account performance · trailing year</h2>'+section(stats)+
        '<p>Equity returns include any cash adjustments. Sharpe uses 252 sessions and a zero risk-free rate. A dash indicates insufficient variation.</p>'
        '<h2>Strategy signals</h2>'+section(ideas))


# Display only. Keep trading and risk allowlists separate.
WATCH = c.SYMBOLS + ("NVDA","TSLA","AMZN","META","GOOGL","IWM","DIA")


def watch(table,money,fast=False):
    def latest():
        prices=c.request("/v2/stocks/quotes/latest?feed=iex&symbols="+",".join(WATCH),market=True)["quotes"]
        rows=[]
        for symbol in WATCH:
            q=prices.get(symbol)
            if not q:
                rows.append([symbol,*["—"]*7,"Missing"])
                continue
            age=time.time()-c.stamp(q["t"])
            bid,ask=c.dec(q["bp"]),c.dec(q["ap"])
            state="Recent" if 0<=age<=30 and 0<bid<=ask else "Stale / invalid"
            bs,az=q.get("bs"),q.get("as")
            ratio="—"
            if state=="Recent" and all(type(x)==int and x>0 for x in (bs,az)):
                ratio=f"{(bs-az)/(bs+az):+.1%}"
            rows.append([symbol,money(bid),bs if bs is not None else "—",money(ask),az if az is not None else "—",money(ask-bid),ratio,q["t"],state])
        recent=sum(row[-1]=="Recent" for row in rows)
        summary=f"<p>Alpaca IEX responded · {recent} of {len(WATCH)} symbols have valid quotes from the last 30 seconds.</p>"
        return summary+table(["Symbol","Bid","Bid lots","Ask","Ask lots","Spread","Imbalance","Quote time (UTC)","Status"],rows,"")
    if fast:
        return section(latest)
    import nasdaq_depth
    return '<h2>IEX quotes · 10-second polling</h2><p>Top of book only · single venue · prices can be stale outside trading hours.</p>'+section(latest)+section(lambda:nasdaq_depth.venues_panel(table))


def preview(form):
    message="No order will be sent."
    if form:
        try:
            args=parse_qs(form.decode("ascii"),max_num_fields=6)
            action=args["action"][0]
            oid=args.get("oid",[""])[0]
            ticket=dict(action=action,oid=oid,symbol=args["symbol"][0],side=args["side"][0],
                        qty=args["qty"][0],limit=args["limit"][0])
            c.plan(**ticket,read=c.request)
            message="Preview passed · no order sent."
        except ValueError as error:
            message="Blocked · "+(str(error) if str(error) in (
                "Order exceeds $1,000","Daily loss stop","Exposure cap","Cash reserve",
                "Missing, stale or invalid quote","Only unfilled limits can be changed",
                "Another order is working for this symbol","Insufficient holdings",
                "Use whole shares and a USD limit rounded to cents","Order is not editable")
                else "Check ticket, order ID or market access.")
        except ERRORS:
            message="Blocked · could not verify current risk."
    return f"""<h2>Paper ticket · preview only</h2><p><strong>{escape(message)}</strong></p>
<form method="post" action="/preview">
<label>Action <select name="action"><option>new</option><option>replace</option><option>cancel</option></select></label>
<label>Symbol <select name="symbol">{''.join('<option>'+k+'</option>' for k in c.SYMBOLS)}</select></label>
<label>Side <select name="side"><option>buy</option><option>sell</option></select></label>
<label>Shares <input name="qty" type="number" min="1" value="1"></label>
<label>Limit USD <input name="limit" type="number" min="1" step=".01" value="100"></label>
<label>Broker order UUID <input name="oid" maxlength="36"></label>
<button>Check risk</button></form><p>For replace or cancel, use the original Alpaca order UUID. Symbol and side come from that order. Cancellations ignore quantity and price.</p>"""
