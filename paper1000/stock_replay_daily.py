"""Isolated equity replay. No worker, network, brokerage, or ledger connection."""
import argparse
import datetime as dt
import json
import math
from decimal import Decimal, ROUND_DOWN
from collections import Counter
from pathlib import Path
import adaptive
from stock_daily import STOCKS, MARKET, RULES, candidates, exit_reason


def sessions(data):
    days = sorted(data[MARKET])
    if not days or set(data)!=set(STOCKS+(MARKET,)):
        raise ValueError("Unexpected universe")
    for rows in data.values():
        if sorted(rows)!=days:
            raise ValueError("Missing session")
        for day,(op,cl) in rows.items():
            if dt.date.fromisoformat(day).weekday()>4 or not all(0<x<math.inf for x in (op,cl)):
                raise ValueError("Bad bar")
    return days


def sale(p,mark,slippage):
    qty = Decimal(p["qty"])
    basis = p["basis"]
    proceeds = fees = 0
    while qty:
        size = min(qty,(Decimal(25)/Decimal(str(mark))).quantize(
            Decimal("0.00000001"),rounding=ROUND_DOWN))
        f = adaptive.sell_fill(size,qty,basis,mark,slip_bps=slippage)
        proceeds += f["proceeds_cents"]-f["fee_cents"]
        fees += f["fee_cents"]
        qty,basis = Decimal(f["remaining_quantity"]),f["remaining_basis_cents"]
    return proceeds,fees


def replay(data,slippage=5,begin="2018-01-01",audit=None):
    days = sessions(data)
    first = next(i for i,d in enumerate(days) if d>=begin)
    if first<200 or len(days)-first<2:
        raise ValueError("Require 200 warm-up bars and two test sessions")
    history = {k:[v[d][1] for d in days[:first]] for k,v in data.items()}
    pos,loss,stats = {},dict.fromkeys(RULES,0),{r:Counter() for r in RULES}
    last_exit = {}
    cash = previous = peak = 100000
    dd = 0
    yearly = {}
    stopped = False

    def equity(marks):
        return cash + sum(int(Decimal(p["qty"])*Decimal(str(marks[p["symbol"]]))*100)
                          for p in pos.values())

    for i in range(first,len(days)):
        day = days[i]
        opening = {s:rows[day][0] for s,rows in data.items()}
        closing = {s:rows[day][1] for s,rows in data.items()}
        final = i==len(days)-1
        locked = stopped or equity(opening)<=previous-2000
        sold = set()
        held = set(pos)
        for r,p in list(pos.items()):
            k = p["symbol"]
            reason = "end" if final else "daily" if locked else exit_reason(history,r,p,i)
            if not reason:
                continue
            received,fee = sale(p,opening[k],slippage)
            cash += received
            pnl = received-p["basis"]
            loss[r] = adaptive.record_realized_loss(loss[r],pnl)
            stats[r].update(net=pnl,fees=fee,closed=1,wins=int(pnl>0))
            last_exit[r] = day
            sold.add(k)
            del pos[r]
            if audit is not None:
                audit.append((day,r,k,"sell",reason,pnl))
            locked |= equity(opening)<=previous-2000
        for r in RULES:
            if final or locked or r in held or not adaptive.entry_allowed(r,loss,()):
                continue
            occupied = sold | {p["symbol"] for p in pos.values()}
            k = next((k for k in candidates(history,r) if k not in occupied),None)
            if k is None:
                continue
            # Reserve the full potential loss of inventory at today's marks.
            budget = min(997,2497-loss[r],1997+cash-previous,cash-3)
            if budget<100:
                continue
            snap = adaptive.LedgerSnapshot(cash,-loss[r],equity(opening)-previous,True)
            if not adaptive.check_entry(snap,budget,3,fresh_quote=True)[0]:
                continue
            f = adaptive.buy_fill(cash,budget,opening[k],slip_bps=slippage)
            cash = f["remaining_cash_cents"]
            pos[r] = dict(symbol=k,qty=f["quantity"],entry=float(f["price"]),index=i,
                          basis=f["notional_cents"]+f["fee_cents"])
            stats[r]["fees"] += f["fee_cents"]
            if audit is not None:
                audit.append((day,r,k,"buy",opening[k],budget))
        for k in history:
            history[k].append(closing[k])
        end = equity(closing)
        stopped = end<=previous-2000
        yearly[day[:4]] = yearly.get(day[:4],0)+end-previous
        peak = max(peak,end)
        dd = max(dd,peak-end)
        previous = end
    if pos or cash-100000!=sum(x["net"] for x in stats.values()) or cash-100000!=sum(yearly.values()):
        raise ValueError("Unreconciled equity")
    # Separate passive reference, two identical tickets with the same cost model.
    ref = adaptive.buy_fill(100000,997,data[MARKET][days[first]][0],slip_bps=slippage)
    cost = 100000-ref["remaining_cash_cents"]
    paid,_ = sale(dict(qty=ref["quantity"],basis=cost),data[MARKET][days[-1]][0],slippage)
    return dict(start=days[first],end=days[-1],sessions=len(days)-first,
                slippage_bps=slippage,equity=cash,net=cash-100000,drawdown=dd,
                yearly=yearly,last_exit=last_exit,strategies=stats,gross_losses=loss,spy_net=2*(paid-cost))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path",type=Path)
    data=json.loads(parser.parse_args().path.read_text())
    print(json.dumps([replay(data,bps,begin) for begin in ("2018-01-01","2024-01-01")
                      for bps in (5,15)],indent=2))
