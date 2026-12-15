"""Build a public market snapshot or import a PRIVATE paper journal locally."""
import json
import sys
import hashlib
from pathlib import Path
import duckdb
import numpy as np


def experiments(prices, dates):
    p = np.asarray(prices, dtype=float)
    r = np.diff(p, axis=0) / p[:-1]
    t = np.arange(65, len(p)-2)
    target = r[t+1]  # decide at t, fill at next close, exit one session later
    train, test = int(.55*len(t)), int(.75*len(t))
    assert train > 100
    runs = []
    for window in (10, 21, 63):
        momentum = p[t]/p[t-window]-1
        vol = np.array([r[i-window:i].std(axis=0) for i in t])
        spread = np.log(p[:, 0]/p[:, 1])
        z = np.array([(spread[i]-spread[i-window:i].mean()) /
                      max(1e-9, spread[i-window:i].std()) for i in t])
        X = np.column_stack((momentum, vol, r[t-1], z))
        fit = X[:train-2]
        X = (X-fit.mean(0))/np.maximum(fit.std(0), 1e-9)
        X = np.column_stack((np.ones(len(X)), X))
        A = X[:train-2]
        beta = np.linalg.solve(A.T@A + np.eye(A.shape[1]), A.T@target[:train-2, 0])
        rank = momentum/np.maximum(vol, 1e-9)
        for name, weights in {
            'Momentum': (momentum > 0)/p.shape[1],
            'Reversal': (momentum < 0)/p.shape[1],
            'Relative value': np.outer(-np.sign(z)*(abs(z)>1), [0.5,-0.5]+[0]*(p.shape[1]-2)),
            'Momentum factor': np.eye(p.shape[1])[rank.argmax(1)],
            'Ridge forecast': np.outer(X@beta > 0, [1.]+[0]*(p.shape[1]-1))
        }.items():
            def score(a,b):
                w = weights[a:b]
                traded = abs(np.diff(w, axis=0, prepend=np.zeros_like(w[:1]))).sum(1)
                traded[-1] += abs(w[-1]).sum()
                net = (w*target[a:b]).sum(1)-.001*traded
                return round(float(100*((1+net).prod()-1)), 4)
            runs.append(dict(strategy=name, window=window, validation=score(train,test-2),
                             holdout=score(test,None)))
    for run in runs:
        run['selected'] = run is max((x for x in runs if x['strategy']==run['strategy']),
                                     key=lambda x:x['validation'])
    return dict(start=dates[t[test]+1], end=dates[-1], validationStart=dates[t[train]+1], runs=runs)


def build(folder, stocks, bars):
    symbols = ['SPY','QQQ'] + sorted(set(stocks)-{'SPY','QQQ'})
    dates = sorted(set.intersection(*(set(stocks[s]) for s in symbols)))[-2500:]
    prices = [[stocks[s][d][0] for s in symbols] for d in dates]
    if not np.isfinite(prices).all() or np.min(prices)<=0:
        raise ValueError('invalid adjusted prices')
    report = experiments(prices, dates)
    report.update(symbols=symbols, fingerprint=hashlib.sha256(json.dumps([symbols,dates,prices]).encode()).hexdigest())
    path = folder/'market.duckdb'
    path.unlink(missing_ok=True)
    with duckdb.connect(str(path)) as db:
        db.execute("""create table bars(symbol varchar, day date, o double, h double, l double,
                    c double, volume double, primary key(symbol,day), check(l>0 and l<=least(o,c)
                    and h>=greatest(o,c) and volume>=0));
                    create table adjusted(symbol varchar, day date, price double check(price>0), primary key(symbol,day));
                    create view returns_daily as select *, price/lag(price) over
                    (partition by symbol order by day)-1 as ret from adjusted;
                    create table experiments(dataset varchar, strategy varchar, lookback int,
                    validation double, holdout double, selected boolean, start_day date, end_day date,
                    primary key(dataset,strategy,lookback))""")
        db.begin()
        db.executemany('insert into bars values (?,?,?,?,?,?,?)',
                       [(s,*row) for s in symbols for row in bars[s]])
        db.executemany('insert into adjusted values (?,?,?)',
                       [(s,d,stocks[s][d][0]) for s in symbols for d in dates])
        db.executemany('insert into experiments values (?,?,?,?,?,?,?,?)',
                       [(report['fingerprint'],x['strategy'],x['window'],x['validation'],x['holdout'],
                         x['selected'],report['start'],report['end']) for x in report['runs']])
        report['missing'] = db.sql("""select count(*) from
           (select symbol,min(day) first_day,max(day) last_day from bars group by symbol) s
           cross join (select distinct day from bars) d anti join bars b
           on s.symbol=b.symbol and d.day=b.day where d.day>=first_day""").fetchone()[0]
        assert db.sql('select count(ret) from returns_daily').fetchone()[0]==(len(dates)-1)*len(symbols)
        db.commit()
    (folder/'experiments.json').write_text(json.dumps(report,allow_nan=False))


def journal(path, source):
    doc = json.loads(Path(source).read_text())
    with duckdb.connect(str(path)) as db:
        db.begin()
        db.execute("""create table if not exists audit(account varchar, seq bigint, at_ms bigint,
          kind varchar, order_id varchar, payload json, primary key(account,seq));
          create index if not exists order_history on audit(account,order_id);
          create or replace view fills as select * from audit where kind='fill';
          create or replace view orders as select * from audit where kind='accepted'""")
        for i,e in enumerate(doc['events']):
            if e['seq'] != i or not doc['account']:
                raise ValueError('invalid journal sequence')
            row = json.dumps(e,sort_keys=True,allow_nan=False)
            old = db.execute('select payload from audit where account=? and seq=?',[doc['account'],i]).fetchone()
            if old and old[0]!=row:
                raise ValueError('journal conflict')
            if not old:
                db.execute('insert into audit values (?,?,?,?,?,?)',
                           [doc['account'],i,e['at'],e['kind'],e.get('id'),row])
        db.commit()


if __name__=='__main__':
    journal(*sys.argv[1:])
