"""Single-user private stream preferences. Never changes the order allowlist."""
from pathlib import Path
from html import escape
import json
import re
import secrets
import time
import tempfile
import controls
import http.client
from panels import WATCH as DEFAULT

FILE=Path.home()/".quantdesk"/"watchlist.json"
TOKEN=secrets.token_hex(24)
assets={}
expires=0


def validate(items):
    if not isinstance(items,(list,tuple)) or not 1<=len(items)<=30 or not all(
            isinstance(s,str) and re.fullmatch(r"[A-Z][A-Z0-9.-]{0,14}",s) for s in items):
        raise ValueError("Choose 1–30 tickers.")
    return tuple(dict.fromkeys(items))


def load():
    try:
        return validate(json.loads(FILE.read_text()))
    except (OSError,ValueError):
        return DEFAULT


def save(items):
    FILE.parent.mkdir(mode=0o700,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=FILE.parent,mode="w",delete=False) as tmp:
        json.dump(validate(items),tmp)
    Path(tmp.name).replace(FILE)


def catalog():
    global assets,expires
    if time.monotonic()>=expires:
        rows=controls.request("/v2/assets?status=active&asset_class=us_equity")
        fresh={a["symbol"]:a.get("name","") for a in rows if a.get("exchange")!="OTC"
               and re.fullmatch(r"[A-Z][A-Z0-9.-]{0,14}",a["symbol"])}
        if not fresh:
            raise ValueError()
        assets,expires=fresh,time.monotonic()+3600
    return assets


def edit(current,form):
    if form.get("base")!=[",".join(current)]:
        raise ValueError("Watchlist changed. Reload and try again.")
    if "reset" in form:
        return DEFAULT
    if "remove" in form:
        return validate([s for s in current if s!=form["remove"][0]])
    symbol=form.get("symbol",[""])[0].strip().upper()
    if symbol not in catalog():
        raise ValueError("Select a listed US ticker from the search results.")
    return validate([*current,symbol])


def editor(current,error=""):
    hidden=f'<input type=hidden name=token value="{TOKEN}"><input type=hidden name=base value="{",".join(current)}">'
    chips="".join(f'<button name=remove value="{s}" aria-label="Remove {s}">{s} ×</button>' for s in current)
    try:
        options="".join(f'<option value="{s}" label="{escape(n)}"></option>' for s,n in sorted(catalog().items()))
    except (OSError,ValueError,KeyError,TypeError,http.client.HTTPException):
        options=""
        error="Symbol directory unavailable. Retry shortly."
    return f"""<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>QuantDesk | Watchlist</title><style>
body{{margin:6vh auto;padding:0 5%;max-width:850px;background:#080f19;color:#ebf3ff;font:16px/1.6 system-ui}}
a,small{{color:#65e6c6}}p{{color:#b6c9db}}form{{display:flex;flex-wrap:wrap;gap:10px;margin:20px 0}}
input,button{{padding:12px;border-radius:8px;background:#14263a;color:white;border:1px solid #416180;font:inherit}}
button{{cursor:pointer}}button:hover,.add{{background:#65e6c6;color:#081222}}strong{{color:#ffb49e}}
</style><a href="/live">← Live IEX</a><h1>My watchlist</h1><small>{len(current)} / 30 · PRIVATE IEX STREAM</small>
<p>Search by ticker or company, select a ticker and add it. Click × to remove. Changes apply immediately to all private Live IEX tabs.</p>
<strong role=alert>{escape(error)}</strong>
<form method=post>{hidden}<input name=symbol aria-label="Search stocks and ETFs" list=assets placeholder="Ticker or company" required autocomplete=off>
<datalist id=assets>{options}</datalist><button class=add>Add ticker</button></form>
<form method=post>{hidden}{chips}</form><form method=post>{hidden}<button name=reset value=yes>Restore original 12</button></form>
<p>Quotes and trades appear when IEX reports activity. Other dashboard panels retain their original symbols.</p></html>"""
