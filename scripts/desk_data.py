"""Build dashboard and existing feeds from the same provider responses."""
import json
import hashlib
import csv
import io
import re
import os
from urllib.parse import urlencode
from html.parser import HTMLParser
import math
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import time
import threading
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, parse_qs
from datetime import datetime, timezone

sys.path.insert(0, str(Path('reviewed/research').resolve()))
import markets

def greeks(forward, strike, years, vol):
    width = vol * math.sqrt(years)
    d = math.log(forward / strike) / width + width / 2
    density = math.exp(-d*d/2) / math.sqrt(2*math.pi)
    return [0.5*math.erfc(-d/math.sqrt(2)), density/(forward*width),
            forward*density*math.sqrt(years)/100]

def surface(chain):
    stamp = datetime.fromisoformat(chain['stamp'])
    grid = {}
    for date, strike, side, bid, ask, iv, oi, forward in chain['rows']:
        days = (datetime.fromisoformat(date+'T08:00:00+00:00')-stamp).total_seconds()/86400
        if side!='C' or not iv or not forward or min(strike,iv,forward,days)<=0:
            continue
        bucket = round(20*strike/forward)*5
        if not 80<=bucket<=120:
            continue
        cell = grid.setdefault(date,{})
        diff = abs(strike/forward*100-bucket)
        if bucket not in cell or diff<cell[bucket][0]:
            cell[bucket]=[diff,strike,forward,iv,*greeks(forward,strike,days/365,iv/100)]
    return grid

def compare(walk, stocks):
    output={}
    for symbol, report in walk.items():
        rows=report['curve']
        dates=sorted(stocks[symbol].keys() & stocks['SPY'].keys())
        start=dates.index(rows[0][0])+1
        assert dates[start-1:]==[r[0] for r in rows] and start>=200
        prices,volume=zip(*(stocks[symbol][d] for d in dates))
        curves=[[r[1] for r in rows]]
        costs=[sum(report['stats'][k+' USD'] for k in ['Fees','Slippage','Impact'])]
        for window in (60,200,0):
            flags=[True]*len(prices)
            if window:
                for i in range(start,len(prices)):
                    flags[i]=prices[i-1]>statistics.fmean(prices[i-window:i])
            nav,_,totals=markets.simulate(prices,volume,{window:flags},start,len(prices),
                                         window,2,2,10,.01,(100000.,0.))
            curves.append([100000.,*nav])
            costs.append(sum(totals[:3]))
        benchmark=[r[2] for r in rows]
        output[symbol]=[dict(nav=nav,stats=markets.risk(nav,benchmark),cost=cost)
                        for nav,cost in zip(curves,costs)]
    return output

def build(folder, executable):
    folder.mkdir(exist_ok=True,parents=True)
    stocks, candles={},{}
    read, equity=markets.read,markets.equity
    fred_lock = threading.Lock()
    macro_sources = {}
    cached_history = None
    def cached_macro(symbol):
        nonlocal cached_history
        if cached_history is None:
            base = 'https://1360847629.github.io/QuantDesk_CPP23/feeds/'
            marker = json.loads(read(base+'refresh.json'))
            raw = read(base+'history.json')
            if hashlib.sha256(raw.encode('utf-8')).hexdigest() != marker['files']['history.json']:
                raise ValueError('Published history digest mismatch')
            cached_history = json.loads(raw)
            if cached_history.get('errors'):
                raise ValueError('Published history contains errors')
        rows = cached_history['macro'][symbol]
        dates = [datetime.fromisoformat(d).date() for d, v in rows]
        limit = 245 if symbol == 'GDP' else 125
        age = (datetime.now(timezone.utc).date()-dates[-1]).days
        if not rows or dates != sorted(set(dates)) or not 0 <= age <= limit or not all(math.isfinite(v) for d,v in rows):
            raise ValueError('Cached macro series failed validation')
        macro_sources[symbol] = dict(mode='previously published FRED observations', through=rows[-1][0])
        print(f'FRED unavailable: using verified published {symbol} through {rows[-1][0]}', flush=True)
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(['observation_date',symbol])
        writer.writerows(rows)
        return out.getvalue()
    def alternate_macro(symbol):
        # BLS publishes the same seasonally adjusted series underlying FRED.
        ids = {'CPIAUCSL':'CUSR0000SA0', 'UNRATE':'LNS14000000'}
        if symbol in ids:
            try:
                year = datetime.now(timezone.utc).year
                rows = {}
                for start in (year-21, year-11, year-1):
                    end = min(start+9, year)
                    url = ('https://api.bls.gov/publicAPI/v2/timeseries/data/'+ids[symbol]
                           +f'?startyear={start}&endyear={end}')
                    result = json.loads(read(url))
                    if result['status'] != 'REQUEST_SUCCEEDED':
                        raise ValueError('BLS request not successful')
                    series = result['Results']['series'][0]
                    if series['seriesID'] != ids[symbol]:
                        raise ValueError('Unexpected BLS series')
                    for item in series['data']:
                        month = int(item['period'][1:])
                        if 1 <= month <= 12 and item['value'] not in ('-', '.'):
                            date = f"{int(item['year']):04d}-{month:02d}-01"
                            value = float(item['value'])
                            if not math.isfinite(value) or value < 0:
                                raise ValueError('Invalid BLS observation')
                            rows[date] = value
                ordered = sorted(rows.items())[-240:]
                if len(ordered) != 240:
                    raise ValueError('Incomplete BLS history')
                for (a,_),(b,_) in zip(ordered,ordered[1:]):
                    x,y = datetime.fromisoformat(a),datetime.fromisoformat(b)
                    if (y.year-x.year)*12+y.month-x.month != 1:
                        print(f'BLS missing observation between {a} and {b}; no interpolation', flush=True)
                age = (datetime.now(timezone.utc).date()-datetime.fromisoformat(ordered[-1][0]).date()).days
                if not 0 <= age <= 125:
                    raise ValueError('BLS observations outside freshness limit')
                macro_sources[symbol] = dict(mode='BLS direct (missing observations omitted)', through=ordered[-1][0], series=ids[symbol])
                out = io.StringIO()
                writer = csv.writer(out)
                writer.writerow(['observation_date',symbol])
                writer.writerows(ordered)
                print(f'Official BLS {symbol} through {ordered[-1][0]}', flush=True)
                return out.getvalue()
            except (URLError, TimeoutError, ValueError, KeyError, IndexError, TypeError) as exc:
                print(f'BLS alternative unavailable for {symbol}: {exc}', flush=True)
        if symbol in ('GDP','FEDFUNDS'):
            try:
                if symbol == 'GDP':
                    key = os.getenv('BEA_API_KEY')
                    if not key:
                        raise ValueError('Free BEA API key not configured')
                    query = urlencode(dict(UserID=key,method='GetData',datasetname='NIPA',
                                           TableName='T10105',Frequency='Q',Year='ALL',ResultFormat='JSON'))
                    try:
                        result = json.loads(read('https://apps.bea.gov/api/data/?'+query))
                    except (URLError, TimeoutError):
                        raise ValueError('BEA request failed') from None
                    rows = {}
                    for item in result['BEAAPI']['Results']['Data']:
                        if str(item['LineNumber']) != '1' or item['SeriesCode'] != 'A191RC':
                            continue
                        period = re.fullmatch(r'(\d{4})Q([1-4])',item['TimePeriod'])
                        if not period or str(item['UNIT_MULT']) not in ('6','9'):
                            raise ValueError('Unexpected BEA GDP units or period')
                        y,q = map(int,period.groups())
                        rows[f'{y:04d}-{3*q-2:02d}-01'] = float(item['DataValue'].replace(',','')) * 10**(int(item['UNIT_MULT'])-9)
                    mode, count, limit, step = 'BEA direct',80,245,3
                else:
                    # Official NY Fed daily effective rate; monthly arithmetic
                    # average of published business-day observations, as in H.15.
                    # Keep this distinct from the historical FRED series until
                    # overlapping monthly values have been validated.
                    from collections import defaultdict
                    daily=defaultdict(dict)
                    year=datetime.now(timezone.utc).year
                    for y in range(year-21,year+1):
                        url=('https://markets.newyorkfed.org/api/rates/unsecured/effr/search.json'
                             +f'?startDate={y}-01-01&endDate={y}-12-31&type=rate')
                        for item in json.loads(read(url))['refRates']:
                            d=item['effectiveDate']
                            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',d):
                                raise ValueError('Unexpected NY Fed date')
                            daily[d[:7]+'-01'][d]=float(item['percentRate'])
                    current=datetime.now(timezone.utc).strftime('%Y-%m-01')
                    rows={d:round(statistics.fmean(v.values()),2) for d,v in daily.items()
                          if d<current and len(v)>=15}
                    # Require agreement with published FRED history before using
                    # a derived monthly series; NY Fed coverage may be shorter.
                    old={d:float(v) for d,v in list(csv.reader(io.StringIO(cached_macro(symbol))))[1:]}
                    overlap=sorted(rows.keys() & old.keys())[-24:]
                    if len(overlap)<12 or any(abs(rows[d]-old[d])>0.011 for d in overlap):
                        raise ValueError('NY Fed monthly aggregation differs from FRED')
                    rows={**old,**rows}
                    mode, count, limit, step = 'NY Fed EFFR monthly aggregate with verified history',240,125,1
                ordered=sorted(rows.items())[-count:]
                if len(ordered)!=count or not all(math.isfinite(v) and v>=0 for d,v in ordered):
                    raise ValueError('Incomplete or invalid official history')
                for (a,_),(b,_) in zip(ordered,ordered[1:]):
                    x,y=datetime.fromisoformat(a),datetime.fromisoformat(b)
                    if (y.year-x.year)*12+y.month-x.month!=step:
                        raise ValueError('Official history gap')
                age=(datetime.now(timezone.utc).date()-datetime.fromisoformat(ordered[-1][0]).date()).days
                if not 0<=age<=limit:
                    raise ValueError('Official observations outside freshness limit')
                macro_sources[symbol]=dict(mode=mode,through=ordered[-1][0])
                out=io.StringIO()
                writer=csv.writer(out)
                writer.writerow(['observation_date',symbol])
                writer.writerows(ordered)
                print(f'Official {mode} {symbol} through {ordered[-1][0]}',flush=True)
                return out.getvalue()
            except (URLError,TimeoutError,ValueError,KeyError,IndexError,TypeError) as exc:
                # Never print a BEA request URL containing its API key.
                print(f'Official alternative unavailable for {symbol}: {type(exc).__name__}',flush=True)
                if isinstance(exc,ValueError) and str(exc) in ('Free BEA API key not configured','BEA request failed','Unexpected BEA GDP units or period','Incomplete or invalid official history','Official history gap','Official observations outside freshness limit','NY Fed monthly aggregation differs from FRED'):
                    print(f'Validation reason: {exc}',flush=True)
        return cached_macro(symbol)
    def capture_response(url):
        if urlsplit(url).hostname == 'fred.stlouisfed.org':
            # Serialize FRED requests and retry transient provider errors only.
            with fred_lock:
                for attempt in range(4):
                    try:
                        payload=read(url)
                        symbol=parse_qs(urlsplit(url).query)['id'][0]
                        macro_sources[symbol]=dict(mode='FRED direct')
                        break
                    except (URLError, TimeoutError) as exc:
                        if attempt == 3 or (isinstance(exc, HTTPError) and exc.code not in (408, 429, 500, 502, 503, 504)):
                            print(f'FRED direct request failed: {exc}', flush=True)
                            payload=alternate_macro(parse_qs(urlsplit(url).query)['id'][0])
                            break
                        delay=2**(attempt+1)
                        if isinstance(exc, HTTPError):
                            retry_after=exc.headers.get('Retry-After', '') if exc.headers else ''
                            if retry_after.isdigit():
                                if int(retry_after)>60:
                                    payload=alternate_macro(parse_qs(urlsplit(url).query)['id'][0])
                                    break
                                delay=max(delay,int(retry_after))
                        print(f'FRED request failed ({exc}); retrying in {delay}s', flush=True)
                        time.sleep(delay)
        else:
            payload=read(url)
        if '/finance/chart/' in url:
            key=url.split('/chart/')[1].split('?')[0]
            item=json.loads(payload)['chart']['result'][0]
            q=item['indicators']['quote'][0]
            stamps=[datetime.fromtimestamp(t,timezone.utc).date() for t in item['timestamp'] if t]
            if len(set(stamps))!=len(stamps):
                raise ValueError(f'Duplicate source sessions for {key}')
            candles[key]={datetime.fromtimestamp(t,timezone.utc).date().isoformat():row
                          for t,*row in zip(item['timestamp'],*(q[k] for k in ('open','high','low','close','volume')),strict=True)
                          if t and all(x is not None and math.isfinite(x) for x in row)
                          and 0<row[2]<=min(row[0],row[3])<=max(row[0],row[3])<=row[1] and row[4]>=0}
        return payload
    def keep(symbol):
        stocks[symbol]=equity(symbol)
        return stocks[symbol]
    markets.read,markets.equity=capture_response,keep
    try:
        history=markets.archive()
        history['macro_sources']=macro_sources
    finally:
        markets.read,markets.equity=read,equity
    exchange=markets.capture()
    for name,payload in [('history',history),('exchange',exchange),('engine',markets.demo())]:
        if payload.get('errors'):
            raise RuntimeError(payload['errors'])
        (folder/(name+'.json')).write_text(json.dumps(payload,allow_nan=False))
    bars={s:[[d,*candles[s][d]] for d in sorted(candles[s].keys() & h.keys())[-756:]]
          for s,h in stocks.items()}
    assert all(len(bars[s])>=500 and bars[s][-1][0]==max(stocks[s]) for s in markets.SYMBOLS)
    tape=''.join(' '.join(map(str,[i,*row[1:]]))+'\n'
                 for i,s in enumerate(['SPY','QQQ']) for row in bars[s])
    bench=json.loads(subprocess.check_output([executable],input=tape,text=True))
    # A broad CI budget catches stalls without treating shared runner jitter as a speedup.
    for b in bench:
        if b["samples"]!=100000 or len(b["ns"])!=4 or b["ns"][0]<=0 or b["ns"][2]>50000:
            raise RuntimeError(f"Benchmark sample or 50 us p99 budget failed: {b}")
    assert len(bench)==4 and all(b['ns']==sorted(b['ns']) and b['rate']>0 for b in bench)
    grid=surface(exchange['options'])
    assert len(grid)>=2 and abs(greeks(100,100,1,.2)[0]-.539827837277)<1e-10
    assert abs(greeks(100,100,1,.2)[2]-.396952547477)<1e-10
    symbols=['SPY','QQQ','AAPL','MSFT','TLT']
    sessions=sorted(set.intersection(*(set(stocks[k]) for k in symbols)))[-253:]
    sample=dict(symbols=symbols,rows=[[d]+[stocks[k][d][0] for k in symbols] for d in sessions])
    assert len(sessions)==253 and all(min(row[1:])>0 for row in sample['rows'])
    data=dict(sample=sample,bars=bars,comparison=compare(history['walk'],stocks),surface=grid,
              bench=bench,platform=platform.machine(),built=markets.now(),
              compiler=subprocess.check_output(['g++','--version'],text=True).splitlines()[0])
    (folder/'desk.json').write_text(json.dumps(data,allow_nan=False,separators=(',',':')))
    import warehouse
    warehouse.build(folder, stocks, bars)
    print('Verified OHLC, strategy alignment, Greeks and matcher',data['bench'])

if __name__=='__main__':
    build(Path(sys.argv[1]),sys.argv[2])
