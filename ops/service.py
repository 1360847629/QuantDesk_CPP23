"""Local, read-only SQL and operational telemetry."""
from pathlib import Path
import logging
import time
import duckdb
from fastapi import FastAPI, HTTPException
from prometheus_client import Gauge, Counter, Histogram, make_asgi_app

api = FastAPI(title='QuantDesk local warehouse')
api.mount('/metrics',make_asgi_app())
root = Path('/feeds')
age = Gauge('qd_snapshot_age_seconds','Time since market database file modification')
rows = Gauge('qd_bars','Validated candles')
errors = Counter('qd_failures','SQL failures')
duration = Histogram('qd_query_seconds','Read-only SQL response time')
log = logging.getLogger('uvicorn.error')


def query(sql, args=(), name='market.duckdb'):
    with duration.time():
        try:
            with duckdb.connect(str(root/name),read_only=True) as db:
                return db.execute(sql,args).fetchall()
        except duckdb.Error as exc:
            errors.inc()
            log.exception('Failed reading %s',name)
            raise HTTPException(503,'Warehouse unavailable') from exc


@api.get('/health')
def health():
    count, latest = query('select count(*),max(day) from bars')[0]
    rows.set(count)
    age.set(max(0,time.time()-(root/'market.duckdb').stat().st_mtime))
    return dict(bars=count,latest=latest)


@api.get('/returns/{symbol}')
def returns(symbol: str):
    return query('select day,ret from returns_daily where symbol=? order by day desc limit 252',
                 [symbol.upper()])


@api.get('/audit/{account}/{order_id}')
def audit(account: str, order_id: str):
    return query('select seq,kind,payload from audit where account=? and order_id=? order by seq',
                 [account,order_id], 'private.duckdb')
