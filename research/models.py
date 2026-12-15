import csv
import io
import math
import statistics as st
from urllib.request import urlopen

import qd


def treasury(year):
    url = ("https://home.treasury.gov/resource-center/data-chart-center/"
           "interest-rates/daily-treasury-rates.csv/" + str(year)
           + "/all?type=daily_treasury_yield_curve&field_tdr_date_value="
           + str(year) + "&page&_format=csv")
    with urlopen(url, timeout=10) as response:
        rows = csv.DictReader(io.StringIO(response.read(400000).decode("utf-8-sig")))
        for row in rows:
            try:
                yield row["Date"], [float(row[f"{n} Yr"]) for n in (1,2,3,5,7,10,20,30)]
            except (KeyError, ValueError, TypeError):
                continue


def curve(rates):
    # Interpolate par yields before stripping semiannual coupons.
    tenors = [1,2,3,5,7,10,20,30]
    if len(rates)!=8 or not all(-5 <= x <= 30 for x in rates):
        raise ValueError("Expected eight par yields in percent")
    dfs, spots = [], []
    for half in range(1,61):
        t = half/2
        j = next(i for i,x in enumerate(tenors) if x >= t)
        i = max(0,j-1)
        w = (t-tenors[i])/(tenors[j]-tenors[i]) if j else 0
        coupon = ((1-w)*rates[i]+w*rates[j])/200
        df = (1-coupon*sum(dfs))/(1+coupon)
        if df <= 0:
            raise ValueError("Inconsistent par yields")
        dfs.append(df)
        spots.append(-100*math.log(df)/t)
    return {"2s10s bp":100*(rates[5]-rates[1]),"10s30s bp":100*(rates[7]-rates[5]),
            "10Y zero %":spots[19],"10Y DF":dfs[19]}, spots


def portfolio(a,b,confidence,shock_a,shock_b):
    if len(a)!=len(b) or not 3<=len(a)<=10000:
        raise ValueError("Use 3–10000 paired returns")
    diff = [x-y for x,y in zip(a,b)]
    var = st.variance(diff)
    w = min(1,max(0,-st.covariance(diff,b)/var)) if var else .5
    series = [w*x+(1-w)*y for x,y in zip(a,b)]
    v,e = qd.risk([-x for x in series],confidence/100)
    return {"Weight A %":w*100,"Weight B %":100*(1-w),"Vol %":st.stdev(series),
            "VaR %":v,"CVaR %":e,"Stress PnL %":w*shock_a+(1-w)*shock_b},series


class Book:
    def __init__(self):
        self.bid, self.ask = {}, {}

    def limit(self,buy,px,size):
        own, opposite = (self.bid,self.ask) if buy else (self.ask,self.bid)
        fills = []
        while size and opposite:
            best = (min if buy else max)(opposite)
            if (buy and best>px) or (not buy and best<px):
                break
            qty = min(size,opposite[best])
            fills.append((best,qty))
            size -= qty
            opposite[best] -= qty
            if not opposite[best]:
                del opposite[best]
        if size:
            own[px] = own.get(px,0)+size
        return fills


def execution(prices,volumes,quantity):
    if len(prices)!=len(volumes) or not 2<=len(prices)<=10000 or min(prices+volumes+[quantity])<=0:
        raise ValueError("Positive prices, volumes and size required")
    twap = st.mean(prices)
    vwap = sum(p*v for p,v in zip(prices,volumes))/sum(volumes)
    book = Book()
    for i in range(1,6):
        book.limit(True,10000-i,i*100)
        book.limit(False,10000+i,(6-i)*100)
    if quantity>1500 or not quantity.is_integer():
        raise ValueError("Use 1–1500 whole units")
    fills = book.limit(True,10005,int(quantity))
    cost = sum(p*q for p,q in fills)/quantity
    inventory = cash = 0
    for p,nxt in zip(prices,prices[1:]):
        center = p-.002*inventory
        if nxt>=center+.01 and inventory>-10:
            inventory-=1
            cash+=center+.01
        elif nxt<=center-.01 and inventory<10:
            inventory+=1
            cash-=center-.01
    return {"TWAP":twap,"VWAP":vwap,"TWAP buy vs VWAP bp":1e4*(twap/vwap-1),
            "Book fill":cost/100,"Book vs mid bp":cost-10000,
            "Maker PnL":cash+inventory*prices[-1],"Inventory":inventory},prices


def pairs(a,b):
    if len(a)!=len(b) or not 7<=len(a)<=10000 or min(a+b)<=0:
        raise ValueError("Use at least seven paired positive prices")
    spread = [x-y for x,y in zip(a,b)]
    pnl, pos, turnover = [0],0,0
    for i in range(5,len(a)-1):
        window = spread[i-5:i]
        sd = st.stdev(window)
        z = (spread[i]-st.mean(window))/sd if sd else 0
        target = -1 if z>1 else 1 if z<-1 else 0
        turnover += abs(target-pos)
        pos = target
        pnl.append(pnl[-1]+pos*(spread[i+1]-spread[i]))
    return {"Gross PnL":pnl[-1],"Pair units traded":turnover,"Final exposure":pos},pnl
