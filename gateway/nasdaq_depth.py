"""Private Nasdaq depth. No network access unless explicitly started with --live."""
import argparse
import importlib.util
import re
from html import escape
from collections import Counter
from decimal import Decimal
import json
import os
from pathlib import Path
import tempfile
import time

ROOT = Path.home()/".quantdesk"
FILE = ROOT/"nasdaq-depth.json"


VENUES = {"XNAS.ITCH": ("Nasdaq", FILE),
          "XNYS.PILLAR": ("NYSE", ROOT/"nyse-depth.json"),
          "ARCX.PILLAR": ("NYSE Arca", ROOT/"arca-depth.json")}


def valid_symbol(s):
    return isinstance(s,str) and re.fullmatch(r"[A-Z][A-Z0-9.-]{0,14}",s)


def readiness():
    return {"key_configured":bool(os.getenv("DATABENTO_API_KEY","").strip()),
            "sdk_installed":importlib.util.find_spec("databento") is not None}


class Book:
    def __init__(self):
        self.orders = {}
        self.levels = {"B":Counter(), "A":Counter()}
        self.ready = False

    def apply(self, action, oid, side, price, size):
        if action == "R":
            self.__init__()
            self.ready = True
            return
        if not self.ready:
            raise ValueError("Missing book reset")
        if action in ("T","F","N"):
            return
        if action not in ("A","C","M") or size <= 0:
            raise ValueError("Unexpected message")
        if action in ("C","M"):
            old_side,old_px,old_size = self.orders.pop(oid)
            remove = size if action=="C" else old_size
            if remove>old_size:
                raise ValueError("Oversized cancel")
            levels = self.levels[old_side]
            levels[old_px] -= remove
            if not levels[old_px]:
                del levels[old_px]
            if action=="C":
                if remove<old_size:
                    self.orders[oid] = old_side,old_px,old_size-remove
                return
        if oid in self.orders or side not in self.levels or not 0<price<2**63-1:
            raise ValueError("Invalid order")
        self.orders[oid] = side,price,size
        self.levels[side][price] += size

    def rows(self,side):
        return [[str(Decimal(p)/10**9),self.levels[side][p]]
                for p in sorted(self.levels[side],reverse=side=="B")]


def publish(data,path=FILE):
    ROOT.mkdir(mode=0o700,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w",dir=ROOT,delete=False) as f:
        json.dump(data,f,allow_nan=False)
    os.replace(f.name,path)


def stream(symbol,dataset="XNAS.ITCH"):
    if not valid_symbol(symbol) or dataset not in VENUES:
        raise ValueError("Unsupported venue or symbol")
    path=VENUES[dataset][1]
    import databento as db
    client = db.Live(key=os.environ["DATABENTO_API_KEY"])
    book = Book()
    previous = -10
    instrument = None
    publish({"state":"waiting"},path)
    try:
        client.subscribe(dataset=dataset,schema="mbo",symbols=[symbol],
                         stype_in="raw_symbol",snapshot=True)
        for r in client:
            if isinstance(r,db.ErrorMsg):
                raise RuntimeError("Feed error")
            if not isinstance(r,db.MBOMsg):
                continue
            if instrument is None:
                instrument = r.instrument_id
            if instrument!=r.instrument_id:
                raise ValueError("Unexpected instrument")
            book.apply(getattr(r.action,"value",r.action),r.order_id,getattr(r.side,"value",r.side),r.price,r.size)
            now = time.monotonic()
            if r.flags & db.RecordFlags.F_LAST and now-previous>=1:
                publish(dict(state="stream",dataset=dataset,symbol=symbol,ts=r.ts_recv/1e9,
                             bids=book.rows("B"),asks=book.rows("A")),path)
                previous = now
    finally:
        publish({"state":"offline"},path)
        client.stop()


def panel(table,watch,path=FILE,dataset="XNAS.ITCH"):
    title = f"<h2>{VENUES[dataset][0]} Level 2 · single venue</h2>"
    if not path.exists():
        return title+"<p>Waiting for a private depth source. IEX quotes above show one level only.</p>"
    data = json.loads(path.read_text())
    if data.get("state") not in ("stream","file"):
        return title+"<p>No active depth snapshot.</p>"
    symbol = data["symbol"]
    if not valid_symbol(symbol) or (watch is not None and symbol not in watch) or data.get("dataset",dataset)!=dataset:
        raise ValueError()
    age = time.time()-float(data["ts"])
    if not 0<=age<1e10:
        raise ValueError()
    if data["state"]=="stream" and age>15:
        return title+"<p>Stale stream · depth hidden until the next update.</p>"
    from datetime import datetime, timezone
    label = "Imported snapshot" if data["state"]=="file" else "Databento · "+dataset
    stamp = datetime.fromtimestamp(data["ts"],timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    html = title+f"<p>{symbol} · {label} · {stamp} · All supplied levels, aggregated by price</p>"
    for key,direction in [("bids",-1),("asks",1)]:
        rows = []
        cumulative = 0
        for px,qty in data[key]:
            price = Decimal(str(px))
            if not price.is_finite() or not 0<price<10**9 or type(qty)!=int or qty<=0:
                raise ValueError()
            if rows and direction*(price-rows[-1][0])<=0:
                raise ValueError()
            cumulative += qty
            rows.append((price,qty,cumulative))
        html += f'<h3>{key.title()} · {len(rows)} levels</h3><div style="max-height:320px;overflow:auto">'+table(["USD","Shares","Cumulative shares"],rows,"Empty side")+"</div>"
    return html


def venues_panel(table):
    missing = [k.split("_")[0] for k,v in readiness().items() if not v]
    note = ("Missing " + " and ".join(missing)) if missing else "Provider permissions require live verification"
    parts=["<h2>US equity depth</h2><p>"+escape(note)+
           ". Separate Nasdaq, NYSE and NYSE Arca books. No consolidated depth.</p>"]
    for dataset,(name,path) in VENUES.items():
        if not path.exists():
            parts.append(f"<p>{name} · no private snapshot</p>")
            continue
        try:
            parts.append(panel(table,None,path,dataset))
        except (OSError,ValueError,TypeError,KeyError,ArithmeticError,AttributeError,OverflowError):
            parts.append(f"<p>{name} · invalid snapshot hidden</p>")
    return "".join(parts)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live",metavar="SYMBOL")
    mode.add_argument("--check",action="store_true")
    parser.add_argument("--dataset",choices=VENUES,default="XNAS.ITCH")
    args=parser.parse_args()
    if args.check:
        print(json.dumps(readiness()))
    elif not all(readiness().values()):
        parser.error("Missing SDK or key. Run --check to inspect configuration.")
    else:
        stream(args.live.upper(),args.dataset)
