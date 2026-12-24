"""Isolated two-leg simulation. No borrow facility, broker or live ledger."""
from math import log
from statistics import mean, pstdev
import json
import simulator as sim
from research import weekly

DAY = weekly.DAY
LEG = 12.50
BORROW = .10  # annual scenario, not a historical borrow quote


def signal(data, t, step):
    # Compare the last two completed closes with the same earlier 30 daily anchors.
    stamps = [t-step-i*DAY for i in range(32)]
    if any(k not in data[a] for k in stamps for a in sim.ASSETS):
        return 0, None
    now, prev, *hist = [log(data["BTC"][k]/data["ETH"][k]) for k in stamps]
    center, sd = mean(hist), pstdev(hist)
    if sd < 1e-9:
        return 0, center
    z, prior = (now-center)/sd, (prev-center)/sd
    if prior >= 2 and 1 <= z < 2:
        return -1, center
    if prior <= -2 and -2 < z <= -1:
        return 1, center
    return 0, center


def replay(data, times, step, cost, borrow=BORROW):
    # Signed units with a fixed gross entry of $25. Short proceeds never fund buys.
    cash = peak = baseline = sim.START
    fees = slip = financing = dd = 0.
    qty = None
    day = last = None
    stopped = ""
    closed = wins = 0
    fee, spread = sim.FEE*cost, sim.SLIP*cost

    def trade(units, marks):
        nonlocal cash, fees, slip
        for q, px in zip(units, marks):
            fill = px*(1+spread if q > 0 else 1-spread)
            charge = abs(q*fill)*fee
            fees += charge
            slip += abs(q*(fill-px))
            cash -= q*fill+charge

    for t in times:
        if day != t//DAY:
            day = t//DAY
            baseline = equity if last is not None else sim.START
            if stopped == "daily":
                stopped = ""
        marks = tuple(data[a][t] for a in ("BTC","ETH"))
        gap = last is not None and t-last != step
        if qty:
            rent = sum(max(-q*p,0) for q,p in zip(qty,previous))*borrow*cost*(t-last)/(365*DAY)
            cash -= rent
            financing += rent
            marked = cash+sum(q*p for q,p in zip(qty,marks))
            # Ordinary signals use only prior prices. Account stops liquidate at current mark.
            reverted = direction*(log(previous[0]/previous[1])-center) >= 0
            if (gap or t == times[-1] or reverted or t-entered >= 7*DAY
                    or equity <= before-.75 or marked <= sim.START-25 or marked <= baseline-20):
                trade([-q for q in qty], marks)
                qty = None
                closed += 1
                wins += int(cash > before)
        elif not stopped and not gap and t != times[-1] and t%DAY == 0:
            direction, center = signal(data,t,step)
            if direction and cash-2*LEG*(fee+spread) > max(sim.START-25, baseline-20):
                before, entered = cash, t
                qty = (direction*LEG/marks[0], -direction*LEG/marks[1])
                trade(qty, marks)
        equity = cash + (sum(q*p for q,p in zip(qty,marks)) if qty else 0.)
        peak = max(peak,equity)
        dd = max(dd,1-equity/peak)
        if equity <= sim.START-25:
            stopped = "cumulative"
            break
        if equity <= baseline-20:
            stopped = "daily"
        previous, last = marks, t
    assert qty is None
    return dict(pnl=cash-sim.START,fees=fees,slippage=slip,borrow=financing,
                closed=closed,wins=wins,drawdown_pct=100*dd,stop=stopped)


def compare(data, start, end, step, name):
    times = sorted(t for t in data["BTC"] if start <= t < end and t in data["ETH"])
    coverage = len(times)*step/(end-start)
    print("COVERAGE",name,coverage,len(times),flush=True)
    if not .99 <= coverage <= 1:
        raise ValueError("Incomplete paired history")
    for cost in (1,2):
        for mode,result in (("pairs",replay(data,times,step,cost)),
                            ("strict",weekly.replay(data,times,cost,step,True,True))):
            print("RESULT",name,mode,cost,json.dumps(result,allow_nan=False),flush=True)


if __name__ == "__main__":
    from research.scale_check import main
    main(compare)
