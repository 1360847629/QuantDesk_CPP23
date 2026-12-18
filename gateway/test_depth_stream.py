import unittest,time,json
from unittest.mock import Mock,patch
from moomoo_web import depth
from depth_stream import Feed,frame,flow

def sample(venue="NASDAQ"):
    return {"symbol":"US.AAPL","type":"ORDER_BOOK","data":dict(exchange=venue,data_time_ms=int(time.time()*1000),
        bid_list=[dict(price=p,volume=100) for p in (11,10)],ask_list=[dict(price=p,volume=80) for p in (12,13)])}

class Stream(unittest.TestCase):
    def setUp(self):
        self.f=Feed("US.AAPL","dummy",time.time()+60,depth)
    def test_flow(self):
        self.assertEqual(flow((10,11,100,50),(10,11,120,40)),30)
        self.assertEqual(flow((10,11,100,50),(11,12,120,40)),170)
    def test_isolation(self):
        f=self.f
        self.assertIsNone(frame(sample(),"US.MSFT"))
        with self.assertRaises(ValueError):frame(sample(None),f.code)
        for v in ["NASDAQ","ARCA"]:
            f.ingest(frame(sample(v),f.code),"WebSocket")
        self.assertEqual(len(f.fresh()),2)
        self.assertIn("REPLAY",f.view(None,1))
        self.assertIn("NASDAQ",f.view(None,1))
        self.assertNotIn("ARCA",f.view(None,1))
        b=frame(sample(),f.code)
        b["exchange_data_time_ms"]-=30000
        f.ingest(b,"WebSocket")
        self.assertEqual(f.count,2)
    def test_limit(self):
        b=frame(sample(),self.f.code)
        for i in range(505):
            b["bid_list"][0]["volume"]=i+1
            self.f.ingest(b,"WebSocket")
        self.assertEqual(len(self.f.history),500)
        self.assertIn("expired",self.f.view(None,1))
        self.assertIn("+1 shares",self.f.view(None,505))
    def test_fallback(self):
        f=self.f
        post=Mock(return_value={"data":[{"code":f.code,"books":[frame(sample(),f.code)]}]})
        self.assertIn("REST snapshots",f.view(post))
        f.view(post)
        post.assert_called_once()
    def test_socket(self):
        try:import websockets.sync.client
        except ImportError:self.skipTest("Optional websocket dependency")
        f=self.f
        with patch("websockets.sync.client.connect") as connect:
            ws=connect.return_value.__enter__.return_value
            ws.recv.side_effect=[json.dumps({"session_id":"ok"}),json.dumps(sample())]
            old=f.ingest
            def take(*a):
                old(*a)
                f.stop.set()
            f.ingest=take
            f.run()
            self.assertEqual(f.count,1)
            self.assertEqual([json.loads(x.args[0])["action"] for x in ws.send.call_args_list],["auth","subscribe","unsubscribe"])
