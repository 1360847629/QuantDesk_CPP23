"""Read-only market adapters. No keys, broker or order submission."""
import csv
import advanced
import io
import json
import math
import statistics as st
import time
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen

SYMBOLS = ('AAPL','MSFT','SPY','QQQ','TLT')
MACRO = {'FEDFUNDS':'Fed funds · %','CPIAUCSL':'CPI · 1982–84 = 100',
         'GDP':'Nominal GDP · USD bn SAAR','UNRATE':'Unemployment · %'}
CB = "https://api.exchange.coinbase.com/products/"


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def read(url):
    with urlopen(Request(url,headers={'User-Agent':'QuantDesk/2 contact github.com/1360847629/QuantDesk_CPP23'}),timeout=15) as resp:
        return resp.read(12000000).decode('utf-8-sig')


def equity(symbol):
    if symbol not in SYMBOLS:
        raise ValueError("Unsupported symbol")
    data=json.loads(read(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=20y&interval=1d"))['chart']['result'][0]
    quote=data['indicators']['quote'][0]
    adjusted=data['indicators']['adjclose'][0]['adjclose']
    bars={}
    for ts,close,adj,volume in zip(data['timestamp'],quote['close'],adjusted,quote['volume'],strict=True):
        if ts and close and adj and volume is not None and time.time()-ts>7*3600 and min(close,adj)>0 and volume>=0:
            day=datetime.fromtimestamp(ts,timezone.utc).date().isoformat()
            bars[day]=(float(adj),float(close)*volume)
    if len(bars)<2520:
        raise ValueError("Insufficient daily history")
    return bars


def macro(symbol):
    data=csv.reader(io.StringIO(read('https://fred.stlouisfed.org/graph/fredgraph.csv?id='+symbol)))
    next(data)
    rows=[[d,float(x)] for d,x in data if x and x!='.']
    return rows[-(80 if symbol=='GDP' else 240):]


def tape(symbol):
    if symbol not in ('BTC','ETH'):
        raise ValueError('Unknown product')
    trades=json.loads(read(CB+symbol+'-USD/trades?limit=100'))
    return [[t['time'],float(t['price']),float(t['size']),t['side']] for t in trades]


def book(symbol):
    if symbol not in ('BTC','ETH'):
        raise ValueError('Unknown product')
    data=json.loads(read(CB+symbol+'-USD/book?level=2'))
    return dict(stamp=data['time'],sequence=data['sequence'],
                rows=[[float(a[0]),float(a[1]),float(b[0]),float(b[1])]
                      for a,b in zip(data['bids'][:20],data['asks'][:20])])


def options():
    payload=json.loads(read('https://www.deribit.com/api/v2/public/get_book_summary_by_currency?currency=BTC&kind=option'))
    chain=[]
    for q in payload['result']:
        name=q['instrument_name']
        _,expiry,strike,side=name.split('-')
        date=datetime.strptime(expiry,'%d%b%y').date().isoformat()
        chain.append([date,float(strike),side,q.get('bid_price'),q.get('ask_price'),
                      q.get('mark_iv'),q.get('open_interest'),q.get('underlying_price')])
    if not chain:
        raise ValueError('No BTC options')
    return dict(stamp=datetime.fromtimestamp(payload['usOut']/1e6,timezone.utc).isoformat(),rows=sorted(chain))


def collect(jobs):
    values,errors={},[]
    with ThreadPoolExecutor(4) as pool:
        pending={name:pool.submit(fn,*args) for name,fn,args in jobs}
        for name,task in pending.items():
            try:
                values[name]=task.result()
            except Exception as err:
                errors.append(name+' unavailable ('+type(err).__name__+')')
    return values,errors


def returns(prices):
    return [y/x-1 for x,y in zip(prices,prices[1:])]


def drawdown(path):
    peak=path[0]
    worst=0.
    for x in path:
        peak=max(peak,x)
        worst=max(worst,1-x/peak)
    return worst


def risk(nav,benchmark,rf=0.):
    # Aligned close-to-close total returns. Annual effective risk-free input.
    r,b=returns(nav),returns(benchmark)
    daily=(1+rf)**(1/252)-1
    excess=[x-daily for x in r]
    active=[x-y for x,y in zip(r,b)]
    def ratio(x,y):
        return x/y if y>1e-12 else None
    beta=ratio(st.covariance(r,b),st.variance(b))
    alpha=None if beta is None else 25200*(st.mean(excess)-beta*(st.mean(b)-daily))
    cagr=(nav[-1]/nav[0])**(252/len(r))-1
    dd=drawdown(nav)
    downside=math.sqrt(st.mean(min(x,0)**2 for x in excess))
    return {'CAGR %':100*cagr,'Sharpe':ratio(st.mean(excess)*math.sqrt(252),st.stdev(r)),
            'Sortino':ratio(st.mean(excess)*math.sqrt(252),downside),
            'Calmar':ratio(cagr,dd),'Max DD %':100*dd,'Alpha %':alpha,'Beta':beta,
            'Information ratio':ratio(st.mean(active)*math.sqrt(252),st.stdev(active))}


def simulate(prices,liquidity,signals,start,end,length,fees,slip,impact,cap,state):
    # Carry cash and adjusted units across folds. Only prior-day volume is available.
    cash,units=state
    nav=[]
    sums=[0.,0.,0.,0.,0.]
    for i in range(start,end):
        p=prices[i]
        target=signals[length][i]
        requested=cash/(1+(fees+slip+impact*math.sqrt(cap))/1e4) if target else -units*p
        adv=liquidity[i-1]
        traded=min(abs(requested),adv*cap)
        side=1 if requested>0 else -1
        penalty=impact*math.sqrt(traded/adv) if adv>0 else 0.
        for j,rate in enumerate((fees,slip,penalty)):
            sums[j]+=traded*rate/1e4
        sums[3]+=traded
        sums[4]+=max(0.,abs(requested)-traded)
        cash=max(0.,cash-side*traded-traded*(fees+slip+penalty)/1e4)
        units=max(0.,units+side*traded/p)
        nav.append(cash+units*p)
    return nav,(cash,units),sums


def walk(dates,prices,liquidity,spy,fee=2.,slip=2.,impact=10.,cap=.01,rf=0.):
    train,step=504,126
    windows=[20,60,120,200]
    if len(dates)<max(windows)+train+step:
        raise ValueError('Insufficient history')
    signals={w:[False]*w+[prices[i-1]>st.fmean(prices[i-w:i]) for i in range(w,len(prices))]
             for w in windows}
    first=max(windows)+train
    state=(100000.,0.)
    equity=[state[0]]
    folds=[]
    total=[0.]*5
    for start in range(first,len(dates),step):
        end=min(start+step,len(dates))
        def score(w):
            run=simulate(prices,liquidity,signals,start-train,start,w,fee,slip,impact,cap,(100000.,0.))
            return run[0][-1]
        best=max(windows,key=score)
        curve,state,tc=simulate(prices,liquidity,signals,start,end,best,fee,slip,impact,cap,state)
        folds.append([dates[start-train],dates[start-1],dates[start],dates[end-1],best,
                      100*(curve[-1]/equity[-1]-1),sum(tc[:3])])
        equity.extend(curve)
        total=[x+y for x,y in zip(total,tc)]
    base=spy[first-1:]
    stats=risk(equity,base,rf)
    stats.update({'Final USD':equity[-1],'Fees USD':total[0],'Slippage USD':total[1],
                  'Impact USD':total[2],'Traded USD':total[3],'Unfilled requests USD':total[4],
                  'TCA bp':sum(total[:3])*10000/total[3] if total[3] else None})
    return dict(stats=stats,folds=folds,curve=[[d,x,1e5*y/base[0]] for d,x,y in zip(dates[first-1:],equity,base)])


def portfolio(history):
    names=list(history)
    dates=sorted(set.intersection(*(set(h) for h in history.values())))
    prices={k:[history[k][d][0] for d in dates] for k in names}
    r={k:returns(p) for k,p in prices.items()}
    corr=[[k]+[st.correlation(r[k],r[j]) for j in names] for k in names]
    nav=[100000.]
    for values in zip(*r.values()):
        nav.append(nav[-1]*(1+st.mean(values)))
    shocks=[]
    for label,start,end in [('Financial crisis','2007-10-09','2009-03-09'),
                            ('COVID selloff','2020-02-19','2020-03-23'),
                            ('2022 tightening','2022-01-03','2022-12-30')]:
        if dates[0]>start or dates[-1]<end:
            continue
        i=next(i for i,d in enumerate(dates) if d>=start)
        j=max(i for i,d in enumerate(dates) if d<=end)
        shocks.append([label,dates[i],dates[j],100*(nav[j]/nav[i]-1),100*drawdown(nav[i:j+1]),
                       100*(prices['SPY'][j]/prices['SPY'][i]-1)])
    return dict(symbols=names,corr=corr,stress=shocks,stats=risk(nav,prices['SPY']),
                dates=[dates[0],dates[-1]],count=len(dates))


def archive():
    values,errors=collect([(s,equity,[s]) for s in SYMBOLS]+[(s,macro,[s]) for s in MACRO])
    stocks={k:values[k] for k in SYMBOLS if k in values}
    output=dict(asof=now(),errors=errors,macro={k:values[k] for k in MACRO if k in values})
    if 'SPY' in stocks and len(stocks)>=2:
        output['portfolio']=portfolio(stocks)
        try:
            output['factors']=advanced.attribution(stocks)
        except Exception as ex:
            errors.append('French factors unavailable ('+type(ex).__name__+')')
        output['walk']={}
        for k,v in stocks.items():
            dates=sorted(v.keys() & stocks['SPY'].keys())
            output['walk'][k]=walk(dates,[v[d][0] for d in dates],[v[d][1] for d in dates],
                                    [stocks['SPY'][d][0] for d in dates])
    return output


def capture():
    jobs=[('options',options,[]),('listed',advanced.listed,[])]
    for s in ('BTC','ETH'):
        jobs.extend([(s+'book',book,[s]),(s+'tape',tape,[s])])
    items,errors=collect(jobs)
    return dict(asof=now(),errors=errors,**items)


def demo():
    import qd
    engine=qd.Matcher()
    orders=[(False,10002,4),(False,10001,2),(False,10001,3),(True,10002,7)]
    matches=[]
    for i,(side,p,q) in enumerate(orders,1):
        matches.extend(engine.limit(side,i,p,q))
    trace=[]
    def record(action,qty,ids):
        trace.append([action,qty,', '.join(f'{i} × {engine.remaining(i)}' for i in ids if engine.remaining(i)) or 'Empty'])
    ids=[1,5,6]
    record('Initial residual ask',0,ids)
    engine.limit(False,5,10002,4,'POST')
    record('Post 4 lots at 10002',0,ids)
    engine.amend(1,10002,5)
    ids=[5,1,6]
    record('Increase order 1 to 5 · loses priority',0,ids)
    record('FOK buy 10 · insufficient liquidity',sum(x[3] for x in engine.limit(True,6,10002,10,'FOK')),ids)
    record('Market buy 3',sum(x[3] for x in engine.market(True,7,3)),ids)
    engine.cancel(5)
    record('Cancel remaining lot of order 5',0,ids)
    record('IOC buy 7 · cancel residual',sum(x[3] for x in engine.limit(True,8,10002,7,'IOC')),ids)
    return dict(bench=qd.measure(),matches=matches,orders=orders,trace=trace,asof=now())


if __name__=='__main__':
    from pathlib import Path
    import sys
    folder=Path(sys.argv[1])
    folder.mkdir(exist_ok=True,parents=True)
    for name,generate in [('history',archive),('exchange',capture),('engine',demo)]:
        payload=generate()
        print(name,payload.get('errors',[]),payload.get('bench',{}))
        if payload.get('errors'):
            raise RuntimeError('Missing source. Retain previous dated publication.')
        if name=='history':
            print('VALIDATED',payload['portfolio']['dates'],payload['portfolio']['count'],
                  list(payload['walk']),len(payload['portfolio']['stress']))
        if name=='exchange':
            print('VALIDATED',len(payload['options']['rows']),'options',payload['BTCbook']['stamp'])
        (folder/(name+'.json')).write_text(json.dumps(payload,allow_nan=False))
