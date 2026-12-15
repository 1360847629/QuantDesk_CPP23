"""Verify actual public feeds without sending orders."""
import json
from websockets.sync.client import connect
from markets import read

for url in ['https://api.nasdaq.com/api/quote/SPY/option-chain?assetclass=etf&limit=100',
            'https://api.nasdaq.com/api/quote/AAPL/option-chain?assetclass=stocks&limit=100']:
    try:
        opt=json.loads(read(url))['data']['table']['rows']
        print('US chain',len(opt),list(opt[0]),str(opt[1])[:350])
    except Exception as e:
        print('US options unavailable:',e)

for product in ['BTC-USD','ETH-USD']:
    with connect("wss://ws-feed.exchange.coinbase.com",open_timeout=10,max_size=16000000) as ws:
        ws.send(json.dumps({"type":"subscribe","product_ids":[product],"channels":["level2_batch"]}))
        snapshot=False
        for i in range(10):
            msg=json.loads(ws.recv(timeout=10))
            if msg['type']=='snapshot':
                snapshot=bool(msg['asks'] and msg['bids'])
            if snapshot and msg['type']=='l2update' and msg['changes']:
                print('VALIDATED',product,'snapshot and depth updates')
                break
        else:
            raise RuntimeError('Missing snapshot or delta')
