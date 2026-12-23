"""Run with python3 -I gateway/dashboard.py. Keep port 8765 private."""
import http.client
import secrets
import hashlib
import time
from getpass import getpass
from http.cookies import SimpleCookie, CookieError
from urllib.parse import parse_qs
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import panels
import iex_feed
import watchlist
import json
import os
import ssl
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer

PORT = 8765
PATHS = ("/v2/account", "/v2/positions", "/v2/orders?status=all&limit=50&direction=desc")


def snapshot():
    headers = {"APCA-API-KEY-ID":os.environ.get("QD_PAPER_KEY_ID","").strip(),
               "APCA-API-SECRET-KEY":os.environ.get("QD_PAPER_SECRET_KEY","").strip()}
    if not all(headers.values()):
        raise ValueError("Missing credentials")
    client = http.client.HTTPSConnection("paper-api.alpaca.markets", timeout=8,
                                         context=ssl.create_default_context())
    try:
        result = []
        for path in PATHS:
            client.request("GET", path, headers=headers)
            response = client.getresponse()
            if response.status != 200:
                raise ValueError("Broker unavailable")
            result.append(json.loads(response.read()))
        return result
    finally:
        client.close()


def number(value):
    n = Decimal(str(value))
    if not n.is_finite():
        raise ValueError()
    return n


def money(value):
    return "—" if value is None else f"${number(value):,.2f}"


def table(columns, rows, empty):
    head = "".join(f"<th>{x}</th>" for x in columns)
    body = "".join("<tr>"+"".join(f"<td>{escape(str(cell))}</td>" for cell in row)+"</tr>"
                   for row in rows)
    if not body:
        body = f'<tr><td colspan="{len(columns)}">{empty}</td></tr>'
    return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def render(account, positions, orders, page="/", form=None):
    if account["currency"]!="USD" or not isinstance(positions,list) or not isinstance(orders,list):
        raise ValueError()
    equity = number(account["equity"])
    delta = equity-number(account["last_equity"])
    unrealized = sum(number(p["unrealized_pl"]) for p in positions)
    metrics = [("Equity",equity),("Cash",account["cash"]),("Buying power",account["buying_power"]),
               ("Equity change¹",delta),("Open P&L",unrealized)]
    cards = "".join(f'<article>{label}<strong class="{("loss" if number(v)<0 else "")}">{money(v)}</strong></article>'
                    for label,v in metrics)
    holdings = table(["Symbol","Units","Avg entry","Mark","Value","Unrealized P&L"],
        [(p["symbol"],number(p["qty"]),money(p["avg_entry_price"]),money(p["current_price"]),
          money(p["market_value"]),money(p["unrealized_pl"])) for p in positions],"No open positions")
    history = table(["Submitted (UTC)","Symbol","Side","Type","Quantity / USD","Filled","Avg fill","Status"],
        [(datetime.fromisoformat(o["submitted_at"].replace("Z","+00:00")).astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
          o["symbol"],o["side"],o["type"],o.get("qty") or money(o.get("notional")),
          o["filled_qty"],money(o.get("filled_avg_price")),o["status"]) for o in orders],
        "No recent orders")
    interval=10 if page=="/quotes" else 60
    refresh=f'<meta http-equiv="refresh" content="{interval}">' if page!="/preview" else ""
    content=(panels.watch(table,money) if page=="/quotes" else panels.preview(form)
             if page=="/preview" else panels.research(positions,account,table,money) if page=="/research" else "")
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{refresh}<title>QuantDesk | Private portfolio</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#080f19;color:#ebf3ff;font:15px/1.55 system-ui;font-variant-numeric:tabular-nums}}
main{{width:min(94%,1280px);margin:4vh auto}}header,.metrics{{display:flex;flex-wrap:wrap;gap:12px;justify-content:space-between;align-items:center}}
small,a,strong{{color:#65e6c6}}small{{letter-spacing:1.5px}}h1{{font-size:clamp(25px,4vw,38px);margin:20px 0 4px}}h2{{font-size:18px;margin:28px 0 10px}}
p,th,article{{color:#a9bbd2}}article,.scroll{{background:#101d2c;border:1px solid #23364d;border-radius:10px}}
article{{padding:18px;flex:1 1 195px;overflow-wrap:anywhere}}strong{{display:block;font-size:23px}}.loss{{color:#ff98aa}}
.scroll{{overflow:auto}}table{{border-collapse:collapse;width:100%;white-space:nowrap;text-align:right}}
td,th{{padding:14px;border-bottom:1px solid #23364d}}td:first-child,th:first-child{{text-align:left}}
nav,form{{display:flex;gap:16px;flex-wrap:wrap;margin-top:20px}}input,select,button{{display:block;border:1px solid #42617c;border-radius:6px;padding:10px;background:#162639;color:white;max-width:100%}}button{{align-self:end;background:#65e6c6;color:#081222;cursor:pointer}}
</style><main><header><b>QuantDesk &nbsp; / &nbsp; Private portfolio</b><small>ALPACA PAPER · READ ONLY</small></header>
<nav><a href="/">Overview</a><a href="/quotes">Market watch</a><a href="/live">Live IEX</a><a href="/research">Risk & signals</a><a href="/preview">Order preview</a></nav><form method="post" action="/logout"><button name="exit" value="1">Sign out</button></form><h1>Account overview</h1><p>Retrieved {now} · USD · {"Auto refresh every "+str(interval)+"s" if refresh else "Manual refresh"} · <a href="{page}">Refresh now</a></p>
<div class="metrics">{cards}</div><p>¹ Equity change since the previous close includes any account adjustments. Open P&L is unrealized.</p>
{content}<h2>Positions · {len(positions)}</h2>{holdings}<h2>Orders · Latest 50</h2>{history}
<p>Simulated funds · Separate from the public browser account · No order entry</p></main></html>"""


def live_page():
    quotes = iex_feed.view(table) if iex_feed.engine else panels.watch(table,money,fast=True)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="2"><title>QuantDesk | Live IEX</title>
<style>
body{{background:#080f19;color:#ebf3ff;font:15px/1.5 system-ui;font-variant-numeric:tabular-nums;margin:4%}}
a,small{{color:#65e6c6}}p,th{{color:#a9bbd2}}.scroll{{overflow:auto}}
table{{border-collapse:collapse;white-space:nowrap;width:100%;background:#101d2c}}
th,td{{padding:11px;text-align:right;border-bottom:1px solid #23364d}}
td:first-child,th:first-child{{text-align:left;color:#65e6c6;position:sticky;left:0;background:#101d2c}}
</style><main><a href="/quotes">← Market watch</a> · <small>PRIVATE / READ ONLY</small>
<h1>US stocks &amp; ETFs · IEX</h1>
<p>Alpaca · Level 1 · screen refreshes every 2 seconds · retrieved {now}</p>{quotes}
<p>Sizes are round lots at the best bid and ask on IEX. Imbalance = (bid lots − ask lots) / total lots.
Quotes may be stale outside trading hours. This view has no order entry.</p></main></html>"""


class Handler(BaseHTTPRequestHandler):
    def authorize(self, form):
        server = self.server
        secure = self.headers["Host"].endswith(".app.github.dev")
        name = "__Host-qd_owner" if secure else "qd_owner"
        session = getattr(server, "session", "")
        cookies = SimpleCookie()
        try:
            cookies.load(self.headers.get("Cookie", ""))
        except CookieError:
            cookies.clear()
        valid = (session and time.monotonic() < server.expires and name in cookies
                 and secrets.compare_digest(cookies[name].value.encode(), session.encode()))
        if valid and self.path != "/logout":
            return True
        redirect = False
        if valid and self.path == "/logout" and form is not None:
            server.session = ""
            redirect = True
        elif self.path == "/login" and form is not None:
            values = parse_qs(form.decode("ascii", "replace")).get("password", [])
            if len(values) == 1 and getattr(server, "owner_digest", None) and secrets.compare_digest(
                    hashlib.sha256(values[0].encode()).digest(), server.owner_digest):
                server.session = secrets.token_urlsafe(32)
                server.expires = time.monotonic() + 900
                redirect = True
        self.send_response(303 if redirect else 401)
        self.send_header("Cache-Control", "private, no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header("Content-Type", "text/html; charset=utf-8")
        if redirect:
            age = 900 if server.session else 0
            self.send_header("Set-Cookie", f"{name}={server.session}; HttpOnly; SameSite=Strict; Path=/; Max-Age={age}" + ("; Secure" if secure else ""))
            self.send_header("Location", "/")
        self.end_headers()
        if not redirect:
            self.wfile.write(b'<!doctype html><meta name="viewport" content="width=device-width"><title>QuantDesk | Owner</title><h1>QuantDesk owner sign-in</h1><form method="post" action="/login"><label>Dashboard password <input required type="password" name="password" autocomplete="current-password"></label> <button>Sign in</button></form>')
        return False


    def log_message(self,*args):
        pass

    def do_POST(self):
        if self.path not in ("/preview","/watch","/login","/logout") or not self.headers.get("Content-Length","").isdigit() or not 0<int(self.headers["Content-Length"])<=1024:
            self.send_error(405)
            return
        self.show(self.rfile.read(int(self.headers["Content-Length"])))

    def do_GET(self):
        self.show(None)

    def show(self,form):
        page=self.path.split("?")[0]
        hosts = {f"localhost:{PORT}",f"127.0.0.1:{PORT}"}
        if os.getenv("CODESPACE_NAME"):
            hosts.add(f'{os.environ["CODESPACE_NAME"]}-{PORT}.app.github.dev')
        if self.headers.get("Host") not in hosts or page not in ("/login","/logout","/","/quotes","/research","/preview","/live","/watch"):
            self.send_error(404)
            return
        if not self.authorize(form):
            return
        if page in ("/login","/logout"):
            self.send_error(404)
            return
        try:
            if page=="/watch" and iex_feed.engine:
                error=""
                if form is not None:
                    data=parse_qs(form.decode())
                    if data.get("token")!=[watchlist.TOKEN]:
                        self.send_error(403)
                        return
                    try:
                        iex_feed.change(watchlist.edit(iex_feed.WATCH,data))
                    except ValueError:
                        error="Check the ticker, keep 1–30 symbols and retry with the current list."
                    else:
                        self.send_response(303)
                        self.send_header("Location","/watch")
                        self.end_headers()
                        return
                body=watchlist.editor(iex_feed.WATCH,error).encode()
            elif page=="/watch":
                self.send_error(404)
                return
            else:
                body = live_page().encode() if page=="/live" else render(*snapshot(),page=page,form=form).encode()
            status = 200
        except (OSError, http.client.HTTPException, ValueError, InvalidOperation, KeyError, TypeError, AttributeError):
            status = 503
            body = b'<title>QuantDesk</title><h1>Paper account unavailable</h1>Check connection and paper credentials. <a href="/">Retry</a>'
        self.send_response(status)
        self.send_header("Content-Type","text/html; charset=utf-8")
        self.send_header("Cache-Control","private, no-store")
        self.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__=="__main__":
    with HTTPServer(("127.0.0.1",PORT),Handler) as server:
        password = os.environ.pop("QD_OWNER_PASSWORD", None)
        if password is None and sys.stdin.isatty():
            password = getpass("Set a private dashboard password for this run (16+ characters): ")
        if not password or len(password.strip()) < 16:
            raise SystemExit("Set QD_OWNER_PASSWORD privately (16+ characters) or start interactively.")
        server.owner_digest = hashlib.sha256(password.encode()).digest()
        del password
        if "--stream" in sys.argv:
            iex_feed.start(record="--record" in sys.argv,native="--native" in sys.argv)
        print("QuantDesk ready. Open private port 8765 in a browser. Ctrl+C stops the server.",flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            if iex_feed.recorder:
                iex_feed.recorder.close()
