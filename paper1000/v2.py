"""Independent paper strategy. Prices include only completed decision bars."""
import math
from statistics import mean, pstdev


def forecast(prices):
    returns = [b/a-1 for a,b in zip(prices,prices[1:])]
    ew = g = returns[0]**2
    for r in returns[1:]:
        ew = .94*ew + .06*r*r
        # Fixed coefficients, long-run one-minute volatility assumption of 10 bp.
        g = .02e-6 + .08*r*r + .90*g
    return max(math.sqrt(ew), math.sqrt(g))


def decide(prices, state, asset, t, cost):
    last = prices[-1]
    prior = prices[:-1]
    center = mean(prior)
    vol = forecast(prices)
    distance = last/center-1
    z = distance/max(pstdev(prior)/center,vol,1e-9)
    short, long = last/prices[-6]-1, last/prices[-16]-1
    path = sum(abs(b-a) for a,b in zip(prior,prior[1:]))
    efficiency = abs(prior[-1]-prior[0])/path if path else 0
    regime = ("volatile" if vol >= .004 else
              "up" if efficiency >= .32 and long > 0 and short > 0 else
              "down" if efficiency >= .32 and long < 0 else "range")
    size = min(200, 200*.001/max(vol,1e-9), max(0,state["equity"])*.20)
    info = dict(regime=regime, volatility=vol, z=z, budget=size)
    p = state["positions"].get(asset)
    action = "hold"
    if p:
        # Protective exits override the normal ten-minute holding period.
        if (last*p["qty"] <= p["cost"]*.99 or regime in ("volatile","down")
                or t-p["entered"] >= 3600):
            action = "sell"
        elif t-p["entered"] >= 600:
            if (p["strategy"]=="momentum" and distance < 0 or
                    p["strategy"]=="reversion" and distance >= 0):
                action = "sell"
    elif t-state.get("last_exit",{}).get(asset,-900) >= 900:
        # Historical movement is a cost hurdle, not a forecast of profit.
        hurdle = cost*1.25
        if regime=="up" and last>max(prior) and long>hurdle and distance>vol:
            action = "momentum"
        elif regime=="range" and efficiency < .32 and z < -2 and center/last-1>hurdle:
            action = "reversion"
    return action, info


def metrics(s):
    stats = s.get("stats",{})
    n = stats.get("n",0)
    avg = stats.get("sum",0)/max(n,1)
    sd = math.sqrt(max(0,stats.get("sq",0)/max(n,1)-avg**2))
    downside = math.sqrt(stats.get("down",0)/max(n,1))
    loss = stats.get("loss",0)
    count = stats.get("closed",0)
    return dict(observations=n, drawdown_pct=100*stats.get("dd",0),
                sharpe=avg/sd if sd and n>=30 else None,
                sortino=avg/downside if downside and n>=30 else None,
                turnover=stats.get("volume",0)/1000, closed=count,
                win_rate=stats.get("won",0)/count if count else None,
                profit_factor=stats.get("gain",0)/loss if loss else None)


def observe(s, previous, stamp):
    d = s.setdefault("stats",{})
    d["peak"] = max(d.get("peak",previous),s["equity"])
    d["dd"] = max(d.get("dd",0),1-s["equity"]/d["peak"])
    if stamp-s["stamp"]==60:
        r = s["equity"]/previous-1
        for key,v in (("n",1),("sum",r),("sq",r*r),("down",min(0,r)**2)):
            d[key] = d.get(key,0)+v


def record(s, asset, value, realized, closed):
    d = s.setdefault("stats",{})
    d["volume"] = d.get("volume",0)+value
    partial = d.setdefault("partial",{})
    partial[asset] = partial.get(asset,0)+realized
    if closed:
        net = partial.pop(asset)
        for key,v in (("closed",1),("won",int(net>0)),("gain",max(net,0)),("loss",max(-net,0))):
            d[key] = d.get(key,0)+v
