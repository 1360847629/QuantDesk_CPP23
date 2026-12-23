"""Offline research only. Minute OHLCV is not executable quote history."""
import argparse
import datetime as dt
import json
from zoneinfo import ZoneInfo
from stock_signals import SYMBOLS, decide
from stock_ledger import open_ledger, read, step

def replay(payload, multiplier):
    import stock_ledger as ledger
    ledger.FEE=.001*multiplier
    ledger.SLIP=.0005*multiplier
    data={a:{int(dt.datetime.fromisoformat(b["t"].replace("Z","+00:00")).timestamp()):b for b in payload["bars"][a]} for a in SYMBOLS}
    common=sorted(set.intersection(*(set(v) for v in data.values())))
    db=open_ledger(":memory:",(1000.,1000.))
    histories={a:[] for a in SYMBOLS}
    peak=1000.
    drawdown=0.
    last_session=None
    for t in common:
        local=dt.datetime.fromtimestamp(t,ZoneInfo("America/New_York"))
        minute=local.hour*60+local.minute
        if local.weekday()>=5 or not 570<=minute<960:
            continue
        session=local.date().isoformat()
        if session!=last_session:
            histories={a:[] for a in SYMBOLS}
            last_session=session
        quotes={a:(data[a][t]["o"]*(1-.0002*multiplier),data[a][t]["o"]*(1+.0002*multiplier)) for a in SYMBOLS}
        s=read(db)
        signals={}
        for m in ("S1","S2"):
            for a in SYMBOLS:
                k=m+":"+a
                h=histories[a]
                if h and h[-1][0]==t-60:
                    signals[k]=decide(h,m,k in s["positions"],.0034*multiplier)
        step(db,t,session,quotes,signals)
        s=read(db)
        equity=s["cash"]+sum(p["qty"]*quotes[k.split(":")[1]][0]*(1-ledger.SLIP)*(1-ledger.FEE) for k,p in s["positions"].items())
        peak=max(peak,equity)
        drawdown=max(drawdown,1-equity/peak)
        for a in SYMBOLS:
            histories[a].append((t,data[a][t]["c"]))
            histories[a]=histories[a][-61:]
    db.close()
    if not common or not s["stamp"]:
        raise ValueError("no usable regular-session observations")
    return dict(cost_multiplier=multiplier,initial=1000,equity=equity,pnl=equity-1000,drawdown_pct=100*drawdown,fills=len(s["fills"]),models=s["models"],open_positions=s["positions"],common_bars=len(common),limitations="IEX minute bars, assumed spreads, regular hours approximation, no exchange holiday/early-close calendar, open positions marked not liquidated")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("input")
    a=p.parse_args()
    with open(a.input) as f:
        data=json.load(f)
    print(json.dumps([replay(data,m) for m in (1,2)],indent=2))
