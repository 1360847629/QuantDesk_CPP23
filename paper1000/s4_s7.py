"""Offline monthly comparisons using the existing shared-pool account simulator."""
import argparse
import json
from pathlib import Path
from statistics import fmean

from portfolio_study import FACTORS, RULES, STOCKS, change, run, schedule, targets, vol
from rotation_study import factor, strength


def variants(rule):
    return ("original", "rotation", "scaled" if rule == "S4" else "skip", "trend")


def select(history, universe, rule, variant, incumbent=None):
    if rule not in ("S4", "S7") or variant not in variants(rule):
        raise ValueError("Unknown strategy or variant")
    if variant == "rotation":
        if rule == "S4":
            return strength(history, universe)
        if tuple(universe) != tuple(FACTORS):
            raise ValueError("Rotation requires the full ETF universe")
        return factor(history, incumbent)
    scores = {}
    hurdle = max(0, change(history["SPY"], 63)) if rule == "S4" else 0
    for symbol in universe:
        p = history[symbol]
        if variant == "trend" and p[-1] <= fmean(p[-200:]):
            continue
        if rule == "S4":
            score = change(p, 63) - hurdle
            if variant == "scaled":
                score /= max(.01, vol(p))
        else:
            # Skip the last month of relative ranking, keeping volatility current.
            window = p[:-21] if variant == "skip" else p
            score = change(window, 126) / max(.01, vol(p))
        if score > 0:
            scores[symbol] = score
    return max(scores, key=scores.get, default=None)


def signals(data, four, seven, stocks=STOCKS, funds=FACTORS):
    def choose(h, names):
        row = targets(h, names)
        row["S4"] = select(h, names, "S4", four)
        row["S7"] = select(h, funds, "S7", seven, choose.previous)
        choose.previous = row["S7"]
        return row
    choose.previous = None
    return schedule(data, stocks, choose)


def metrics(data, plan, rules, year=2018, slip=5):
    row = run(data, plan, rules, slip, f"{year}-01-01")
    return {k: row[k] for k in ("net", "drawdown", "sharpe")} | {
        "trades": sum(d["trades"] for d in row["details"].values())}


def study(data):
    results = {}
    for rule, universe in (("S4", STOCKS), ("S7", FACTORS)):
        for variant in variants(rule):
            def plan(names):
                if rule == "S4":
                    return signals(data, variant, "original", stocks=names)
                return signals(data, "original", variant, funds=names)
            full = plan(universe)
            row = results[rule + "_" + variant] = {
                f"{year}_{cost}": metrics(data, full, (rule,), year, cost)
                for year in (2018, 2024) for cost in (5, 15)}
            if variant != "rotation":
                row["excluding"] = {
                    k: metrics(data, plan([s for s in universe if s != k]), (rule,))["net"]
                    for k in universe}
    for four, seven in (("original", "original"), ("scaled", "trend"), ("scaled", "rotation")):
        full = signals(data, four, seven)
        results[f"portfolio_{four}_{seven}"] = {
            f"{year}_{cost}": metrics(data, full, RULES, year, cost)
            for year in (2018, 2024) for cost in (5, 15)}
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    print(json.dumps(study(json.loads(parser.parse_args().path.read_text())), indent=2))
