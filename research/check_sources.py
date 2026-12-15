"""Connectivity and schema checks for optional external feeds."""
from concurrent.futures import ThreadPoolExecutor
import json
from urllib.request import Request,urlopen

def probe(url):
    try:
        with urlopen(Request(url,headers={"User-Agent":"QuantDesk/2 contact github.com/1360847629/QuantDesk_CPP23"}),timeout=14) as r:
            data=r.read(12000000)
        print(url,len(data),repr(data[:95]),repr(data[-50:]))
    except Exception as e:
        print(url,str(e))

if __name__=='__main__':
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(probe,[
            'https://query1.finance.yahoo.com/v8/finance/chart/AAPL?range=20y&interval=1d',
            'https://query1.finance.yahoo.com/v8/finance/chart/SPY?range=20y&interval=1d',
            'https://stooq.com/q/d/l/?s=spy.us&i=d',
            'https://cdn.cboe.com/api/global/delayed_quotes/options/SPY.json',
            'https://www.deribit.com/api/v2/public/get_book_summary_by_currency?currency=BTC&kind=option',
            'https://api.exchange.coinbase.com/products/BTC-USD/book?level=2',
            'https://api.exchange.coinbase.com/products/ETH-USD/trades?limit=100',
            *['https://fred.stlouisfed.org/graph/fredgraph.csv?id='+s for s in ('FEDFUNDS','CPIAUCSL','GDP','UNRATE')]
        ]))
    from websockets.sync.client import connect
    with connect("wss://ws-feed.exchange.coinbase.com",open_timeout=10,max_size=16000000) as ws:
        ws.send(json.dumps({"type":"subscribe","product_ids":["BTC-USD"],"channels":["level2_batch"]}))
        for i in range(3):
            msg=json.loads(ws.recv(timeout=10))
            print("socket",msg["type"],len(msg.get("bids",[])),msg.get("message",""))
