"""Check that live C++ output reaches the FastAPI browser bridge."""
import json
from websockets.sync.client import connect

for s in ['ETH','BTC']:
    with connect('ws://127.0.0.1:8077/native/'+s,open_timeout=10) as ws:
        first,second=(json.loads(ws.recv(timeout=20)) for _ in range(2))
        assert first['updates']<second['updates']
        assert len(second['rows'])==20 and second['product']==s+'-USD'
        print('VALIDATED native bridge',s,second['time'])
