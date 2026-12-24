"""Research policies. Hourly closes end at decision time, oldest first."""
import math
from statistics import fmean

DAY = 86400
RULES = ("momentum", "mean_reversion", "weekly")


def pick(hourly, rule):
    if set(hourly) != {"BTC","ETH"} or rule not in RULES:
        return None
    if rule=="weekly":
        if any(len(v)!=29 or not all(math.isfinite(x) and x>0 for x in v)
               for v in hourly.values()):
            return None
        # Monthly trend with positive weekly confirmation across both assets.
        if any(v[-1]<=v[-8] for v in hourly.values()):
            return None
        strength={k:v[-1]/v[0]-1 for k,v in hourly.items() if v[-1]>fmean(v)}
        return max(strength,key=strength.get) if strength and max(strength.values())>0 else None
    if any(len(v)!=73 or not all(math.isfinite(x) and x>0 for x in v)
           for v in hourly.values()):
        return None
    choices = {}
    for asset, v in hourly.items():
        last = v[-1]
        change = last/v[-25]-1
        if rule == "momentum":
            # Confirm a daily breakout with breadth and a rising three-day baseline.
            if (all(w[-1]>w[-25] for w in hourly.values())
                    and last > max(v[-25:-1])*1.001 and .02 < change < .08
                    and fmean(v[-24:]) > fmean(v[-72:-24])):
                choices[asset] = change
        else:
            # Require a recovery already in progress after a one-day sell-off.
            if (change < -.04 and last > min(v[-7:])*1.01
                    and last > max(v[-3:-1]) and last < fmean(v[-24:])*.985):
                choices[asset] = -change
    return max(choices,key=choices.get,default=None)


def select(histories):
    """Trailing closed P&L in cents, excluding the current period."""
    scores = {}
    for rule, trades in histories.items():
        # Discard the single biggest winner to avoid relying on an outlier.
        if len(trades)>=5 and sum(trades)>max(trades):
            scores[rule] = sum(trades)-max(trades)
    return max(scores,key=scores.get,default=None)


class Policy:
    @staticmethod
    def entry(intent,t,bid,ask,budget):
        if (not intent or budget<500 or t%3600!=60 or
                not (0 < bid <= ask and ask-bid <= (ask+bid)*.00050000001)):
            return None
        rule,close=intent
        if rule not in RULES or not math.isfinite(close) or close<=0 or abs(ask/close-1)>.005:
            return None
        if rule=="weekly":
            # Retain the shared momentum loss counter across holding horizons.
            return "momentum",ask*1.15
        return rule,ask*(1.06 if rule=="momentum" else 1.03)

    @staticmethod
    def exit_due(p,t,bid):
        p["peak"]=max(p.get("peak",p["entry"]),bid)
        if p.get("weekly"):
            return bid <= p["peak"]*.94 or t-p["entered"] >= 7*DAY or bid>=p["target"]
        trend=p["key"]=="momentum"
        return (bid<=p["entry"]*.98 or bid>=p["target"]
                or t-p["entered"] >= (2*DAY if trend else DAY)
                or (p["peak"]>=p["entry"]*1.025 and bid<=p["peak"]*.985))
