"""Offline BTC/ETH volume-reversal study. No private database access."""
import argparse
import json
import math
import statistics
import zipfile
from collections import Counter
from typing import NamedTuple

import runtime39 as engine
from crypto392 import DAY, Policy as BasePolicy

HOUR = 3600


class Bar(NamedTuple):
    opening: float
    low: float
    high: float
    close: float
    volume: float


def aggregate(rows):
    """Only use a UTC hour when all 60 traded minutes are present."""
    if len(rows) != 60 or rows[0][0] % HOUR:
        return None
    for i, (stamp, low, high, opening, close, volume) in enumerate(rows):
        if (stamp != rows[0][0]+60*i or not 0 < low <= opening <= high
                or not low <= close <= high or not math.isfinite(high)
                or not 0 < volume < math.inf):
            return None
    return Bar(rows[0][3], min(x[1] for x in rows), max(x[2] for x in rows),
               rows[-1][4], sum(x[5] for x in rows))


def load(path):
    prices, hours = {}, {}
    with zipfile.ZipFile(path) as z:
        meta = json.loads(z.read("manifest.json"))
        start, end = meta["start"], meta["end_exclusive"]
        if meta["granularity"] != 60 or start % 60 or end % 60 or end-start < 30*DAY:
            raise ValueError("Expected aligned Coinbase minute bars")
        for k in engine.CRYPTO:
            rows = json.loads(z.read(k+".json"))
            if any(a[0] >= b[0] for a,b in zip(rows,rows[1:])):
                raise ValueError("Duplicate or unordered candles")
            if rows[0][0] < start or rows[-1][0] >= end:
                raise ValueError("Manifest mismatch")
            prices[k] = engine.simulator.traded_closes(rows,end)
            hours[k] = {}
            for i,row in enumerate(rows):
                if row[0] % HOUR == 0:
                    bar = aggregate(rows[i:i+60])
                    if bar:
                        hours[k][row[0]+HOUR] = bar
            del rows
    return start,end,prices,hours


def score(history, wait, relative=False):
    if len(history) != 25+wait or any(b is None for b in history):
        return None
    event = history[24]
    prior = history[:24]
    volume = event.volume / statistics.median(b.volume for b in prior)
    drop = 1-event.low/event.opening
    floor = min(b.low for b in prior)
    threshold = .02
    if relative:
        typical = statistics.median((b.high-b.low)/b.opening for b in prior)
        threshold = max(.008, 2*typical)
        if history[-1].close <= floor:
            return None
    if volume < 2 or drop < threshold or event.low >= floor:
        return None
    if event.close < event.low + .5*(event.opening-event.low):
        return None
    if wait and (history[-1].close <= event.close or history[-1].low < event.low):
        return None
    return drop*volume/threshold


def decisions(dataset, wait, relative=False):
    start,end,_,hours = dataset
    for t in range((start//HOUR+1)*HOUR,end-DAY-60,HOUR):
        candidates = {}
        for k,series in hours.items():
            bars = [series.get(j) for j in range(t-(24+wait)*HOUR,t+1,HOUR)]
            strength = score(bars,wait,relative)
            if strength is not None:
                candidates[k] = strength
        if candidates:
            yield t,max(candidates,key=candidates.get)


class Policy(BasePolicy):
    @staticmethod
    def exit_due(p,t,bid):
        return bid <= .98*p["entry"] or bid >= p["target"] or t-p["entered"] >= DAY


def replay(dataset, signals, spread=5, delay=1, *, year_totals=False, entry_prices=None, observe=None):
    if not 0 <= spread <= 10 or delay not in (1,2,5):
        raise ValueError("Invalid spread or delay")
    start,end,prices,_ = dataset
    state = dict(cash=100000,initial=100000,positions={},seen={},losses=dict.fromkeys(engine.MODELS,0),
                 baseline=100000,day="",fills=0,stopped=[],halt=False,cooldown={})
    stats = Counter()
    exits = []
    peak = 100000

    def record(t,k,side,key,f):
        stats["fees"] += f["fee_cents"]
        if side == "sell":
            gain = f["realized_cents"]
            exits.append((t,gain))
            if year_totals:
                from datetime import datetime, timezone
                year = datetime.fromtimestamp(t,timezone.utc).year
                stats[str(year)] += gain
                stats[str(year)+"_closed"] += 1
            stats[k] += gain
            stats[k+"_exits"] += 1
            stats["wins"] += int(gain>0)

    class TimedPolicy(Policy):
        @staticmethod
        def entry(intent,t,bid,ask,budget):
            # Base quote guard checks elapsed time relative to the hourly signal.
            if not intent or t%HOUR != delay*60:
                return None
            return BasePolicy.entry(intent,t-(delay-1)*60,bid,ask,budget)

    for decision,k in signals:
        if exits and exits[-1][0] >= decision:
            continue
        fill = decision+delay*60
        entries = prices if entry_prices is None else entry_prices
        if end-fill < DAY or fill not in entries[k]:
            continue
        for t in range(fill,end+1,60):
            if t != fill and t not in prices[k]:
                continue
            px = entries[k][t] if t==fill else prices[k][t]
            intent = ("mean_reversion", prices[k][decision]) if t==fill else None
            quote = (intent, px*(1-spread/20000), px*(1+spread/20000))
            engine.tick(state,t,{k:quote},record,TimedPolicy)
            equity = engine.equity(state)
            if observe is not None:
                observe(t, equity)
            peak = max(peak,equity)
            stats["drawdown"] = max(stats["drawdown"],peak-equity)
            if not state["positions"]:
                break
        if state["positions"]:
            raise ValueError("Missing quotes for final exit")
    net = state["cash"]-100000
    if net != sum(p for _,p in exits):
        raise ValueError("Ledger mismatch")
    return dict(stats, closed=len(exits), net=net, spread=spread, delay=delay,
                without_best=net-max([0]+[p for _,p in exits]),
                late=sum(p for t,p in exits if t>=start+240*DAY))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path")
    data = load(parser.parse_args().path)
    for relative,wait in ((False,0),(False,1),(True,0),(True,1)):
        signals = list(decisions(data,wait,relative))
        for spread,delay in ((5,1),(10,1),(0,1),(5,2)):
            print(json.dumps(dict(relative=relative,wait=wait,signals=len(signals),
                                  **replay(data,signals,spread,delay))),flush=True)

