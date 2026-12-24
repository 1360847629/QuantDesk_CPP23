"""Compare weekday sensitivity. Input is JSON Lines from replay393.py."""
import json
import statistics
import sys
from replay393 import VARIANTS


def compare(rows):
    expected = {(v,b,d) for v in VARIANTS for b in (0,5,10) for d in range(7)}
    actual = {(r["rule"],r["spread"],r["weekday"]) for r in rows}
    if actual != expected or len(rows) != len(expected):
        raise ValueError("Expected one observation per scenario")
    for rule in VARIANTS:
        for spread in (0,5,10):
            group = [r for r in rows if r["rule"]==rule and r["spread"]==spread]
            stats = {key:statistics.median(r[key] for r in group)
                     for key in ("net","closed","drawdown","without_best","late")}
            yield dict(rule=rule, spread=spread, profitable=sum(r["net"]>0 for r in group),
                       median=stats)


if __name__=="__main__":
    print(json.dumps(list(compare(list(map(json.loads,sys.stdin)))),indent=2))
