"""Isolated sensitivity study on the V3.9.2 weekly BTC/ETH strategy."""
import argparse
import json
import math
import statistics
from datetime import datetime, timezone
from crypto392 import DAY, Policy, pick
from replay392 import load
import runtime39 as engine

VARIANTS = ("weekly", "steady", "pullback")


def choose(bars, variant):
    if variant not in VARIANTS:
        raise ValueError(variant)
    if variant == "weekly":
        return pick(bars, "weekly")
    if set(bars) != set(engine.CRYPTO):
        return None
    scores = {}
    for asset, v in bars.items():
        if len(v) != 29 or not all(math.isfinite(x) and x > 0 for x in v):
            return None
        if v[-1] <= v[0] or v[-1] <= statistics.fmean(v):
            return None  # Both markets must confirm the monthly trend.
        daily = [math.log(b/a) for a, b in zip(v, v[1:])]
        if variant == "steady":
            # Require a positive week and a monthly gain excluding the best day.
            if v[-1] <= v[-8] or sum(daily) <= max(daily):
                continue
            scores[asset] = sum(daily) / math.sqrt(sum(x*x for x in daily))
        elif v[-8] > v[-1] > v[-2]:
            # Prefer a weekly laggard only after a positive closing day.
            scores[asset] = v[-8]/v[-1] - 1
    return max(scores, key=scores.get, default=None)


def summarize(events, cutoff):
    pnl = [value for _, value in events]
    return dict(net=sum(pnl), closed=len(pnl), wins=sum(x>0 for x in pnl),
                without_best=sum(pnl)-max([0]+pnl),
                late=sum(v for t,v in events if t>=cutoff))


def replay(dataset, variant, weekday, spread):
    start,end,data = dataset
    if not 0 <= spread <= 10 or weekday not in range(7):
        raise ValueError("Invalid spread or weekday")
    state = dict(cash=100000, initial=100000, positions={}, seen={},
                 losses=dict.fromkeys(engine.MODELS,0), baseline=100000,
                 day="", fills=0, stopped=[], halt=False, cooldown={})
    events = []
    fees = 0
    peak = 100000
    drawdown = 0

    def record(t, asset, side, key, fill):
        nonlocal fees
        fees += fill["fee_cents"]
        if side == "sell":
            events.append((t, fill["realized_cents"]))

    blocked_until = start-1
    first = ((start + DAY-1)//DAY)*DAY
    days = range(first, end, DAY)
    for decision in days:
        if end-decision-60 <= 7*DAY:
            break
        if datetime.fromtimestamp(decision,timezone.utc).weekday() != weekday:
            continue
        if decision <= blocked_until:
            continue
        bars = {k:[d.get(t,0) for t in range(decision-28*DAY,decision+1,DAY)]
                for k,d in data.items()}
        asset = choose(bars,variant)
        if not asset:
            continue
        prices = data[asset]
        for t in range(decision+60,end+1,60):
            if t not in prices:
                if t == decision+60:
                    break
                continue
            intent = ("weekly",prices[decision]) if t == decision+60 else None
            price = prices[t]
            quote = (intent, price*(1-spread/20000), price*(1+spread/20000))
            engine.tick(state,t,{asset:quote},record,Policy)
            if asset in state["positions"]:
                state["positions"][asset]["weekly"] = True
            equity = engine.equity(state)
            peak = max(peak,equity)
            drawdown = max(drawdown,peak-equity)
            if not state["positions"]:
                break
        # The next scheduled decision cannot reopen on the same minute as an exit.
        if state["positions"]:
            raise ValueError("Missing liquidation data")
        if events and events[-1][0] >= decision+7*DAY:
            blocked_until = events[-1][0]
    report = summarize(events,start+240*DAY)
    if report["net"] != state["cash"]-100000:
        raise ValueError("Ledger mismatch")
    return dict(rule=variant, weekday=weekday, spread=spread,
                fees=fees, drawdown=drawdown, **report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path")
    args = parser.parse_args()
    dataset = load(args.path)
    for spread in (5,0,10):
        for rule in VARIANTS:
            for weekday in range(7):
                print(json.dumps(replay(dataset,rule,weekday,spread)),flush=True)
