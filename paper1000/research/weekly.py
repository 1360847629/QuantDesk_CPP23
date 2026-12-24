"""Frozen V3 weekly candidate. In-memory research only, no account access."""
import json
import sys
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import simulator as sim
import v2
from research import v3, portfolio

DAY = 86400
WEEK = 7 * DAY
# Require a weekly move greater than twice stressed round-trip friction.
HURDLE = 2 * ((1 + 2*sim.FEE)*(1 + 2*sim.SLIP)/((1 - 2*sim.FEE)*(1 - 2*sim.SLIP)) - 1)


def leader(data, t, interval=60):
    """Only completed bars strictly before execution t. Missing anchors veto entry."""
    scores = {}
    for a in sim.ASSETS:
        now, week, month = (data[a].get(t-interval-offset) for offset in (0, WEEK, 30*DAY))
        if not all((now, week, month)) or now <= month:
            return None
        scores[a] = now/week - 1
    best = max(scores, key=scores.get)
    return best if scores[best] > HURDLE else None


def rising(data, t, interval):
    # BTC above a rising 100-day average (compare with 20 days earlier).
    btc = [data["BTC"].get(t-interval-i*DAY) for i in range(120)]
    return bool(all(btc) and btc[0] > sum(btc[:100])/100 > sum(btc[20:])/100)


def trail(data, asset, t, interval):
    # Freeze at entry to avoid widening an exit in response to losses.
    from statistics import pstdev
    x = [data[asset].get(t-interval-i*DAY) for i in range(15)]
    if not all(x):
        return None
    return min(.10, max(.03, 2.5*pstdev(a/b-1 for a,b in zip(x,x[1:]))))


def replay(data, times, multiplier, interval=60, regime=False, adaptive=False, scaled=False):
    if scaled and (regime or not adaptive):
        raise ValueError("Scaled entry uses adaptive exits and replaces the strict filter")
    plans = {a: {"budget": 25} for a in sim.ASSETS}
    with closing(sim.ledger(":memory:")) as db, patch.object(sim, "FEE", sim.FEE*multiplier), patch.object(sim, "SLIP", sim.SLIP*multiplier):
        state = sim.read(db)
        high = 0
        width = .06
        for t in times:
            held = next(iter(state["positions"]), None)
            target = held
            if t == times[-1] or any(t-interval not in data[a] for a in sim.ASSETS):
                target = None
            elif held and data[held][t-interval] <= (1-width) * high:
                target = None
            elif t % WEEK == 4*DAY:  # Monday 00:00 UTC
                target = leader(data, t, interval)
                if target and regime and not rising(data, t, interval):
                    target = None
                if target and not held and scaled:
                    # Only size at entry. No weekly top-ups or regime-only exits.
                    if any(t-interval-i*DAY not in data["BTC"] for i in range(120)):
                        continue
                    plans[target] = {"budget": 25 if rising(data, t, interval) else 12.50}
                if target and not held and adaptive:
                    width = trail(data, target, t, interval)
                    if width is None:
                        target = None
                # Exit before rotating. Never own two positions, even intrabar.
                if held and target != held:
                    target = None
            if not held and not target:
                continue  # no open risk or equity change while flat
            signals = {a: ("sell" if a == held and a != target else
                           "momentum" if a == target and not held else "hold")
                       for a in sim.ASSETS}
            marks = {a: data[a][t] for a in sim.ASSETS}
            sim.step(db, t, marks, signals, plans)
            state = sim.read(db)
            if state["positions"]:
                high = max(high, marks[target])
            else:
                high = 0
            if state["stop"] == "cumulative":
                break
        assert not state["positions"]
        metrics = v2.metrics(state)
        return dict(pnl=state["pnl"], fees=state["fees"], fills=state["fills"],
                    closed=metrics["closed"], drawdown_pct=metrics["drawdown_pct"],
                    stop=state["stop"], win_rate=metrics["win_rate"])


def main(folder, mode):
    data = {a: v3.load(Path(folder)/(a+".json")) for a in sim.ASSETS}
    common = sorted(set.intersection(*(set(d) for d in data.values())))
    cut = common[0] + .7*(common[-1]-common[0])
    for name, times in (("development", [t for t in common[240:] if t < cut]),
                        ("holdout", [t for t in common if t >= cut])):
        if mode == "trend" and name == "development":
            continue  # identical baseline already recorded in run 51227676409
        for m in (1, 2):
            if mode == "trend":
                result = portfolio.replay(data, times, "trend", m)
            else:
                result = replay(data, times, m)
            print("V3RESULT", json.dumps(dict(mode=mode, split=name, cost=m,
                  first=times[0], last=times[-1], bars=len(times),
                  missing=(times[-1]-times[0])//60+1-len(times), result=result),
                  allow_nan=False), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
