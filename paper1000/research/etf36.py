"""Offline monthly ETF research. One $25 allocation divided across up to 3 entries."""
import json
import numpy as np
from research import etf35 as base


def target(x, held, mode, hurdle):
    if mode in ("dynamic", "fixed50", "fixed75"):
        # Each core lot starts with $6.25. Retained lots drift with returns.
        # One quarter remains dedicated to rotation. Idle lots earn no interest.
        core = len(base.SYMBOLS)
        count = {"fixed50": 2, "fixed75": 3}.get(mode, 1+int(x[0,5]>0)+int(x[0,2]>0))
        basket = target(x, held, "basket", hurdle)
        return {**{core+i: base.CAP/4 for i in range(count)},
                **{j: None if v is None else v/4 for j,v in basket.items()}}
    if mode == "hybrid":
        # Separate core lot even when the rotating basket also selects SPY.
        core = len(base.SYMBOLS)
        basket = target(x, held, "basket", hurdle)
        return {core: base.CAP/2, **{j: None if v is None else v/2 for j,v in basket.items()}}
    if mode == "passive":
        return {0: base.CAP}
    if mode == "carry":
        pick = base.choose(x,None,hurdle)
        return {} if pick is None else dict([pick])
    if mode != "basket":
        raise ValueError(mode)
    eligible = (x[:,5]>0) & (x[:,2]>0)
    if x[0,5] <= 0:
        eligible[:6] = False
    ranked = sorted(np.flatnonzero(eligible),key=lambda j:-x[j,6])
    # Keep a position while it remains eligible and in the top five.
    keep = {j:None for j in ranked[:5] if j in held}
    for j in ranked[:3]:
        if len(keep)==3:
            break
        if j not in held and x[j,2]/6 > hurdle+.002:
            keep[j] = min(1.,.15/x[j,4])*base.CAP/3
    return keep


def replay(prices, rows, mode, m):
    if mode in ("hybrid","dynamic","fixed50","fixed75"):
        assert prices.shape[1] == len(base.SYMBOLS) and base.SYMBOLS[0] == "SPY"
        copies = 1 if mode == "hybrid" else 3
        prices = np.column_stack([prices]+[prices[:,0]]*copies)
    fee, slip = m*.001, m*.0005
    buy = (1+slip)*(1+fee)
    sell = (1-slip)*(1-fee)
    hurdle = buy/sell-1
    reviews = {entry:x for entry,_,x,_ in rows}
    end = rows[-1][1]
    cash = peak = previous = base.START
    shadow = base.START
    held = {}
    fees = friction = maxdd = exposure = 0.
    trades = wins = days = daily_stops = 0
    stop = False
    for t in range(rows[0][0],end+1):
        marks = prices[t]
        value = cash + sum(q*marks[j] for j,(q,_,_) in held.items())
        daily = value <= previous-base.DAILY
        stop = value <= base.START-base.STOP
        if t == end or daily or stop or t in reviews:
            desired = {} if t == end or daily or stop else target(reviews[t],held,mode,hurdle)
            net = value-sum(q*marks[j]*(1-sell) for j,(q,_,_) in held.items() if j not in desired)
            if net <= previous-base.DAILY or net <= base.START-base.STOP:
                daily = net <= previous-base.DAILY
                desired = {}
            for j in list(held):
                if j in desired:
                    continue
                q,spy,budget = held.pop(j)
                gross = q*marks[j]
                cash += gross*sell
                shadow += spy*marks[0]*sell
                fees += gross*(1-slip)*fee
                friction += gross*slip
                trades += 1
                wins += int(gross*sell > budget)
            # A matching SPY lot is a return attribution benchmark, not a second account.
            for j,budget in desired.items():
                if j in held:
                    continue
                marked = cash+sum(q*marks[k] for k,(q,_,_) in held.items())
                if marked-budget*(1-1/buy) <= max(base.START-base.STOP,previous-base.DAILY):
                    continue
                assert 0 < budget <= min(cash,base.CAP)
                cash -= budget
                shadow -= budget
                held[j] = (budget/buy/marks[j],budget/buy/marks[0],budget)
                fees += budget*fee/(1+fee)
                friction += budget*slip/buy
        invested = sum(q*marks[j] for j,(q,_,_) in held.items())
        equity = cash+invested
        peak = max(peak,equity)
        maxdd = max(maxdd,1-equity/peak)
        exposure += invested
        days += 1
        previous = equity
        daily_stops += int(daily)
        if stop or equity <= base.START-base.STOP:
            stop = True
            break
    assert not held
    return dict(pnl=float(cash-base.START),matched_spy=float(shadow-base.START),
                drawdown_pct=float(maxdd*100),fees=float(fees),slippage=float(friction),
                trades=trades,wins=wins,avg_invested=float(exposure/days),
                daily_stops=daily_stops,stop=bool(stop))


def main():
    dates, prices = base.dataset()
    months = [i for i in range(252,len(dates)-1) if dates[i][:7]!=dates[i+1][:7]]
    rows = [(i+1,k+1,base.features(prices,i),None) for i,k in zip(months,months[1:])]
    for name,lo,hi in (("earlier","2007","2013"),("development","2013","2020"),("reused","2020","2027")):
        sample = [r for r in rows if lo<=dates[r[0]][:4]<hi and dates[r[1]][:4]<hi]
        print("WINDOW",name,dates[sample[0][0]],dates[sample[-1][1]],len(sample))
        for m in (1,2):
            for mode in ("momentum","carry","basket","spy"):
                runner = replay if mode in ("carry","basket") else base.replay
                print("RESULT",name,mode,m,json.dumps(runner(prices,sample,mode,m),allow_nan=False))


if __name__ == "__main__":
    main()
