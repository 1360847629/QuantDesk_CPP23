"""Monthly US equity and ETF research. Offline only, USD cents."""
import argparse
import json
import math
from collections import Counter
from decimal import Decimal
from statistics import fmean, stdev
from pathlib import Path

import adaptive
from portfolio_bars import STOCKS, SECTORS, FACTORS, UNIVERSE
from stock_replay_daily import sale

RULES = ("S3","S4","S7","S9")


def change(p,n):
    return p[-1]/p[-1-n]-1


def vol(p):
    return stdev(b/a-1 for a,b in zip(p[-64:-1],p[-63:]))*math.sqrt(252)


def targets(h,stocks=STOCKS):
    spy = h["SPY"]
    if min(map(len,h.values())) < 200:
        raise ValueError("Missing warmup")
    sector = max(SECTORS,key=lambda k:change(h[k],126))
    leader = max(stocks,key=lambda k:change(h[k],63))
    factor = max(FACTORS,key=lambda k:change(h[k],126)/max(.01,vol(h[k])))
    regime = None
    if spy[-1]>fmean(spy[-200:]) and vol(spy)<.30:
        regime = "QQQ" if vol(spy)<.20 and change(h["QQQ"],63)>change(spy,63) else "SPY"
    return {"S3":sector if change(h[sector],126)>0 else None,
            "S4":leader if change(h[leader],63)>max(0,change(spy,63)) else None,
            "S7":factor if change(h[factor],126)>0 else None,
            "S9":regime}


def schedule(data,stocks=STOCKS,selector=targets):
    days = sorted(data["SPY"])
    if set(data)!=set(UNIVERSE) or any(sorted(d)!=days for d in data.values()):
        raise ValueError("Missing session or symbol")
    if any(not (0<op<math.inf and 0<cl<math.inf)
           for d in data.values() for op,cl in d.values()):
        raise ValueError("Bad quote")
    h = {k:[] for k in data}
    plan = {}
    for i,day in enumerate(days):
        if day>="2018-01-01" and (not i or day[:7]!=days[i-1][:7]):
            plan[day] = selector(h,stocks)
        for k in data:
            h[k].append(data[k][day][1])
    return plan


def run(data,plan,rules,slip=5,start="2018-01-01",passive=None,*,split=False,trail=False,half=False):
    days = sorted(d for d in data["SPY"] if d>=start)
    if len(days)<2 or days[0] not in plan:
        raise ValueError("Start on a month boundary")
    pos = {}
    stats = {r:Counter() for r in rules}
    cash = prev = peak = 100000
    returns = []
    yearly = Counter()
    dd = 0
    halt = False
    wanted = {}
    for day in days:
        def equity(field):
            return cash+sum(int(Decimal(p["qty"])*Decimal(str(data[p["symbol"]][day][field]))*100)
                            for p in pos.values())
        if day in plan:
            wanted = {}
            for r in rules:
                if split and r=="S4":
                    for symbol in plan[day]["leaders"]:
                        wanted[(r,symbol)] = symbol
                else:
                    wanted[(r,None)] = passive or plan[day][r]
        final = day==days[-1]
        halt |= equity(0)<=prev-2000
        blocked = set()
        for slot,p in list(pos.items()):
            r = slot[0]
            if p["stop"]:
                blocked.add(p["symbol"])
            if final or halt or p["stop"] or wanted.get(slot)!=p["symbol"]:
                received,fee = sale(p,data[p["symbol"]][day][0],slip)
                pnl = received-p["basis"]
                stats[r].update(net=pnl,loss=max(0,-pnl),fees=fee,trades=1)
                cash += received
                del pos[slot]
                halt |= equity(0)<=prev-2000
        if day in plan and not halt and not final:
            for slot,k in wanted.items():
                r = slot[0]
                if k is None or slot in pos or k in blocked:
                    continue
                # Full-loss reservation, including open holdings and fees.
                loss = stats[r]["loss"]
                reserved = sum(p["basis"] for key,p in pos.items() if key[0]==r)
                limit = 248 if (split or half) and r=="S4" else 497
                size = min(limit,2497-loss-reserved,1997+cash-prev,cash-3)
                snap = adaptive.LedgerSnapshot(cash,-loss,equity(0)-prev,True)
                if size<100 or not adaptive.check_entry(snap,size,3,fresh_quote=True)[0]:
                    continue
                f = adaptive.buy_fill(cash,size,data[k][day][0],slip_bps=slip)
                pos[slot] = dict(symbol=k,stop=False,high=data[k][day][0],qty=f["quantity"],basis=cash-f["remaining_cash_cents"])
                cash = f["remaining_cash_cents"]
                stats[r]["fees"] += f["fee_cents"]
        if trail:
            for slot,p in pos.items():
                if slot[0]=="S4":
                    price = data[p["symbol"]][day][1]
                    p["high"] = max(p["high"],price)
                    p["stop"] = price <= .85*p["high"]
        close = equity(1)
        halt = close<=prev-2000
        returns.append(close/prev-1)
        peak = max(peak,close)
        dd = max(dd,peak-close)
        yearly[day[:4]] += close-prev
        prev = close
    if pos or cash-100000!=sum(s["net"] for s in stats.values()) or sum(yearly.values())!=cash-100000:
        raise ValueError("Unreconciled fills")
    sd = stdev(returns)
    return dict(net=cash-100000,drawdown=dd,sharpe=round(fmean(returns)/sd*math.sqrt(252),3)
                if sd else None,yearly=yearly,details=stats)


def study(data):
    plan = schedule(data)
    report = {}
    for start in ("2018","2024"):
        for slip in (5,15):
            def evaluate(rules,passive=None,*,split=False,trail=False,half=False):
                return run(data,plan,rules,slip,start+"-01-01",passive)
            row = {r:evaluate((r,)) for r in RULES}
            row["combined"] = evaluate(RULES)
            for k in ("SPY","QQQ"):
                row[k] = evaluate(tuple(range(4)),k)
            report[start+"_"+str(slip)] = row
    report["exclude_one_2018_5"] = {k:run(data,schedule(data,[s for s in STOCKS if s!=k]),RULES)["net"] for k in STOCKS}
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path",type=Path)
    print(json.dumps(study(json.loads(parser.parse_args().path.read_text())),indent=2))
