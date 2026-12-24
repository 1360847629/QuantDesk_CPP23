"""Paired tests for S4 and S7. No network or worker access."""
import argparse
import json
from pathlib import Path
from statistics import fmean
from portfolio_study import FACTORS, STOCKS, RULES, change, vol, schedule, run, targets


def strength(h, stocks):
    # Require leadership over both three and six months.
    scores = {}
    for k in stocks:
        excess = [change(h[k],n)-max(0,change(h["SPY"],n)) for n in (63,126)]
        if min(excess)>0:
            scores[k] = fmean(excess)
    return max(scores,key=scores.get,default=None)


def factor(h, incumbent):
    scores = {}
    for k in FACTORS:
        p = h[k]
        returns = [change(p,n) for n in (63,126,189)]
        if sum(x>0 for x in returns)>=2 and fmean(returns)>0:
            scores[k] = fmean(returns)/max(.01,vol(p))
    best = max(scores,key=scores.get,default=None)
    if incumbent in scores and scores[incumbent]>=.9*scores[best]:
        return incumbent
    return best


def paired(data, stocks=STOCKS):
    def choose(h, names):
        original = targets(h,names)
        original["new4"] = strength(h,names)
        original["new7"] = factor(h,choose.previous)
        choose.previous = original["new7"]
        return original
    choose.previous = None
    all_signals = schedule(data,stocks,choose)
    for label in ("base","S4","S7","both"):
        plan = {}
        for day,row in all_signals.items():
            plan[day] = {r:row["new"+r[-1]] if r in ("S4","S7") and label in (r,"both")
                         else row[r] for r in RULES}
        yield label,plan


def compare(data):
    results = {}
    for label,plan in paired(data):
        cases = {}
        for year in ("2018","2024"):
            for cost in (5,15):
                cases[year+"_"+str(cost)] = run(data,plan,RULES,cost,year+"-01-01")
        for rule in ("S4","S7"):
            cases[rule] = run(data,plan,(rule,))
        results[label] = cases
    for name in STOCKS:
        for label,plan in paired(data,[s for s in STOCKS if s!=name]):
            results[label].setdefault("excluding",{})[name] = run(data,plan,RULES)["net"]
    return results


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path",type=Path)
    data = json.loads(parser.parse_args().path.read_text())
    print(json.dumps(compare(data),indent=2))
