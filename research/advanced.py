"""Listed equity contracts and daily Fama-French plus momentum attribution."""
from datetime import datetime, timezone
import csv
import io
import re
import zipfile
from urllib.request import Request,urlopen
import numpy as np

FRENCH='https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/'
FACTORS=['Mkt-RF','SMB','HML','RMW','CMA','Mom']
CBOE='https://www.cboe.com/us/options/market_statistics/symbol_data/csv/'

def download(url):
    with urlopen(Request(url,headers={'User-Agent':'QuantDesk/2 contact github.com/1360847629/QuantDesk_CPP23'}),timeout=20) as f:
        return f.read(16000000)

def listed():
    data=download(CBOE).decode('utf-8-sig')
    tickers=['AAPL','MSFT','NVDA','AMZN','TSLA','META','GOOGL','SPY','QQQ']
    out={k:[] for k in tickers}
    today=datetime.now(timezone.utc).date().isoformat()
    def price(s):
        return float(s) if s and float(s)>0 else None
    for r in csv.DictReader(io.StringIO(data)):
        name=r['Symbol']
        if name not in out or r['Expiration']<today or r['Call/Put'] not in ('P','C'):
            continue
        out[name].append([r['Expiration'],float(r['Strike Price']),r['Call/Put'],
                          price(r['Bid Price']),price(r['Ask Price']),price(r['Last Price']),
                          int(r['Volume']),int(r['Bid Size']),int(r['Ask Size'])])
    if not any(out[k] for k in tickers[:7]):
        raise ValueError('No unexpired single-stock contracts')
    return dict(stamp=datetime.now(timezone.utc).isoformat(timespec='seconds'),
                chains={k:sorted(v,key=lambda row:row[:3]) for k,v in out.items() if v})

def parse_daily(data,count):
    rows={}
    for row in csv.reader(io.StringIO(data)):
        if not row or not re.fullmatch(r'\d{8}',row[0].strip()) or len(row)!=count+1:
            continue
        d=datetime.strptime(row[0].strip(),'%Y%m%d').date().isoformat()
        x=list(map(float,row[1:]))
        if min(x)>-99 and np.isfinite(x).all():
            rows[d]=[v/100 for v in x]
    return rows

def french(name,n):
    with zipfile.ZipFile(io.BytesIO(download(FRENCH+name+'_CSV.zip'))) as z:
        item=next(k for k in z.namelist() if k.lower().endswith('.csv'))
        return parse_daily(z.read(item).decode('latin1'),n)

def fit(x,y):
    x=np.asarray(x,dtype=float)
    y=np.asarray(y,dtype=float)
    design=np.column_stack((np.ones(len(y)),x))
    coef,_,rank,_=np.linalg.lstsq(design,y,rcond=None)
    if rank!=design.shape[1] or len(y)<60 or np.var(y)<1e-16:
        raise ValueError('Insufficient independent observations')
    residual=y-design@coef
    # Euler decomposition of sample variance, allowing negative contributions.
    cov=(x-x.mean(axis=0)).T@(y-y.mean())/(len(y)-1)
    shares=coef[1:]*cov/np.var(y,ddof=1)
    unexplained=np.var(residual,ddof=1)/np.var(y,ddof=1)
    return {'Alpha %':float(coef[0]*25200),'R²':float(1-unexplained),
            'Residual vol %':float(np.std(residual,ddof=1)*np.sqrt(252)*100),
            'Residual share %':float(100*unexplained),
            'loadings':[[k,float(beta),float(100*part)] for k,beta,part in zip(FACTORS,coef[1:],shares)]}

def attribution(stocks):
    ff=french('F-F_Research_Data_5_Factors_2x3_daily',6)
    mom=french('F-F_Momentum_Factor_daily',1)
    days=sorted(set.intersection(*(set(h) for h in stocks.values())))
    allff=sorted(ff)
    prior=dict(zip(allff[1:],allff))
    pairs=[(a,b) for a,b in zip(days,days[1:]) if b in mom and prior.get(b)==a][-756:]
    if len(pairs)<252:
        raise ValueError('Insufficient aligned factor data')
    x=[ff[b][:5]+mom[b] for a,b in pairs]
    rf=np.array([ff[b][5] for a,b in pairs])
    r={k:np.array([v[b][0]/v[a][0]-1 for a,b in pairs]) for k,v in stocks.items()}
    results={'Equal weight':fit(x,np.mean(list(r.values()),axis=0)-rf)}
    results.update({k:fit(x,y-rf) for k,y in r.items()})
    return dict(start=pairs[0][1],end=pairs[-1][1],count=len(pairs),results=results)
