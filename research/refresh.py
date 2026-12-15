"""Validate the actual deployed artifact, not just the scheduled job status."""
import hashlib
import json
import os
from datetime import datetime,timezone,timedelta
from pathlib import Path
from urllib.request import urlopen
import sys

UTC=timezone.utc
FILES=['history.json','exchange.json','engine.json']


def validate(data,now):
    def age(stamp,limit):
        delta=now-datetime.fromisoformat(stamp.replace('Z','+00:00'))
        if not -timedelta(minutes=5)<=delta<=limit:
            raise ValueError('Stale or future timestamp '+stamp)
    h,x,e=(data[k] for k in FILES)
    for payload in data.values():
        age(payload['asof'],timedelta(hours=36))
        if payload.get('errors'):
            raise ValueError(payload['errors'])
    age(x['listed']['stamp'],timedelta(hours=36))
    age(x['options']['stamp'],timedelta(hours=36))
    for sym in ['BTC','ETH']:
        age(x[sym+'book']['stamp'],timedelta(hours=36))
        age(x[sym+'tape'][0][0],timedelta(hours=36))
    dates={'equities':h['portfolio']['dates'][1],'factors':h['factors']['end']}
    limits={'equities':8,'factors':150,'GDP':245,'CPIAUCSL':125,'FEDFUNDS':125,'UNRATE':125}
    for k,series in h['macro'].items():
        dates[k]=series[-1][0]
    for k,limit in limits.items():
        age(dates[k]+'T00:00:00+00:00',timedelta(days=limit))
    if len(h['walk'])<5 or sorted(x['listed']['chains'])!=sorted(['AAPL','MSFT','NVDA','AMZN','TSLA','META','GOOGL','SPY','QQQ']):
        raise ValueError('Incomplete instrument coverage')
    for r in h['factors']['results'].values():
        if abs(sum(a[2] for a in r['loadings'])+r['Residual share %']-100)>1e-5:
            raise ValueError('Variance attribution mismatch')
    return dates


def digest(content):
    return hashlib.sha256(content).hexdigest()


def build(folder):
    blobs={k:(folder/k).read_bytes() for k in FILES}
    payloads={k:json.loads(v) for k,v in blobs.items()}
    now=datetime.now(UTC)
    dates=validate(payloads,now)
    marker=dict(checked=now.isoformat(timespec='seconds'),trigger=os.getenv('GITHUB_EVENT_NAME','local'),
                run=os.getenv('GITHUB_RUN_ID','local'),attempt=os.getenv('GITHUB_RUN_ATTEMPT','1'),
                revision=os.getenv('GITHUB_SHA','local'),through=dates,
                files={k:digest(v) for k,v in blobs.items()})
    (folder/'refresh.json').write_text(json.dumps(marker))
    print('VALIDATED freshness',dates,'Cboe contracts',sum(map(len,payloads['exchange.json']['listed']['chains'].values())))
    payloads['history.json']['asof']='2001-01-01T00:00:00+00:00'
    try:
        validate(payloads,now)
    except ValueError:
        print('VALIDATED stale dataset rejection')
    else:
        raise RuntimeError('Stale data accepted')


def verify(base):
    run=os.environ['GITHUB_RUN_ID']
    def fetch(name):
        with urlopen(base.rstrip('/')+'/feeds/'+name+'?check='+run,timeout=20) as response:
            return response.read(16000000)
    marker=json.loads(fetch('refresh.json'))
    if marker['run']!=run or marker['revision']!=os.environ['GITHUB_SHA'] or marker['attempt']!=os.environ['GITHUB_RUN_ATTEMPT']:
        raise RuntimeError('Previous deployment still visible')
    data={}
    for k in FILES:
        raw=fetch(k)
        if digest(raw)!=marker['files'][k]:
            raise RuntimeError('Incorrect public digest '+k)
        data[k]=json.loads(raw)
    validate(data,datetime.now(UTC))
    print('VALIDATED published hashes',run,marker['trigger'],marker['checked'],marker['through'])


if __name__=='__main__':
    if sys.argv[1]=='build':
        build(Path(sys.argv[2]))
    else:
        verify(sys.argv[2])
