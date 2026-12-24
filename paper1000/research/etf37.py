"""Fixed 50/50 initial budgets. No rebalancing of the core. Historical research only."""
import json
from research import etf36 as engine


def main(modes=("basket","hybrid","passive")):
    dates, prices = engine.base.dataset()
    months = [i for i in range(252,len(dates)-1) if dates[i][:7]!=dates[i+1][:7]]
    rows = [(i+1,k+1,engine.base.features(prices,i),None) for i,k in zip(months,months[1:])]
    for name,lo,hi in (("earlier","2007","2013"),("development","2013","2020"),
                       ("reused","2020","2027"),("continuous","2007","2027")):
        sample = [r for r in rows if lo<=dates[r[0]][:4]<hi and dates[r[1]][:4]<hi]
        print("WINDOW",name,dates[sample[0][0]],dates[sample[-1][1]],len(sample))
        for m in (1,2):
            for mode in modes:
                r = engine.replay(prices,sample,mode,m)
                print("RESULT",name,mode,m,json.dumps(r,allow_nan=False))


if __name__ == "__main__":
    main()
