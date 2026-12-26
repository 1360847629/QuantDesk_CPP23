"""Fixed S4 ranking comparisons. Offline, no position size changes."""
import argparse
import json
from math import sqrt
from pathlib import Path
from statistics import fmean

from portfolio_study import RULES, STOCKS, change, schedule, targets, vol
from s4_s7 import FACTORS, metrics, select

METHODS = ("original", "scaled", "partial", "downside", "trend_scaled", "hold", "trend_hold")


def penalty(p, method):
    if method == "downside":
        losses = [min(0, b/a-1) for a, b in zip(p[-64:-1], p[-63:])]
        return max(.01, sqrt(252*fmean(x*x for x in losses)))
    sigma = max(.01, vol(p))
    return sqrt(sigma) if method == "partial" else sigma


def leader(h, names, method, prior=None):
    if method not in METHODS:
        raise ValueError(method)
    if method in ("original", "scaled"):
        return select(h, names, "S4", method)
    scores = {}
    hurdle = max(0, change(h["SPY"], 63))
    for name in names:
        p = h[name]
        excess = change(p, 63) - hurdle
        if excess <= 0 or (method in ("trend_scaled", "trend_hold") and p[-1] <= fmean(p[-200:])):
            continue
        scores[name] = excess / penalty(p, method)
    best = max(scores, key=scores.get, default=None)
    if method in ("hold", "trend_hold") and prior in scores and scores[prior] >= .90*scores[best]:
        return prior
    return best


def plans(data, names=STOCKS):
    previous = {}
    def choose(h, stocks):
        row = targets(h, stocks)
        row["S7"] = select(h, FACTORS, "S7", "trend")
        for method in METHODS:
            previous[method] = leader(h, stocks, method, previous.get(method))
        return {**row, **previous}

    rows = schedule(data, names, choose)
    for method in METHODS:
        yield method, {day: {**row, "S4": row[method]} for day, row in rows.items()}


def study(data):
    results = {}
    for method, plan in plans(data):
        results[method] = {
            label: {f"{year}_{cost}": metrics(data, plan, rules, year, cost)
                    for year in (2018, 2024) for cost in (5, 15)}
            for label, rules in (("alone", ("S4",)), ("portfolio", RULES))}
        results[method]["excluding"] = {}
    for omit in STOCKS:
        for method, plan in plans(data, [s for s in STOCKS if s != omit]):
            results[method]["excluding"][omit] = metrics(data, plan, ("S4",))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    print(json.dumps(study(json.loads(parser.parse_args().path.read_text())), indent=2))
