"""S4 concentration and stop-loss experiments using the existing monthly simulator."""
import argparse
import json
from pathlib import Path
from rotation_study import STOCKS, RULES, strength, factor, targets, schedule, run


def ranked(h, stocks):
    first = strength(h, stocks)
    if first is None:
        return ()
    second = strength(h,[k for k in stocks if k!=first])
    return (first,second) if second else (first,)


def signals(data, stocks):
    def choose(h,names):
        row = targets(h,names)
        row["leaders"] = ranked(h,names)
        row["S4"] = next(iter(row["leaders"]),None)
        row["S7"] = factor(h,choose.last)
        choose.last = row["S7"]
        return row
    choose.last = None
    return schedule(data,stocks,choose)


def compare(data):
    outputs = {}
    for omit in (None,*STOCKS):
        plan = signals(data,[k for k in STOCKS if k!=omit])
        for split,trail,name in [(False,False,"prior"),(False,False,"half"),(True,False,"split"),
                                 (False,True,"trail"),(True,True,"combined")]:
            row = outputs.setdefault(name,{"exclude":{}})
            for year,cost in ([(2018,5)] if omit else [(2018,5),(2018,15),(2024,5),(2024,15)]):
                result = run(data,plan,RULES,cost,f"{year}-01-01",split=split,trail=trail,half=name=="half")
                if omit:
                    row["exclude"][omit] = result["net"]
                else:
                    row[f"{year}_{cost}"] = result
    return outputs


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path",type=Path)
    print(json.dumps(compare(json.loads(parser.parse_args().path.read_text())),indent=2))
