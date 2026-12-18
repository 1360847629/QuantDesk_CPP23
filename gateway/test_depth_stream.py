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
        self.assertIn("unspecified",frame(sample(None),f.code)["exchange"])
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

    def test_documented_push(self):
        f=self.f
        msg=sample()
        del msg['data']['exchange']
        for qty in [123,321]:
            msg['data']['bid_list'][0]['volume']=qty
            f.ingest(frame(msg,f.code),'WebSocket')
        page=f.view(None)
        self.assertIn('Receiving depth',page)
        self.assertIn('OFI —',page)
        self.assertIn('321',page)
        self.assertNotIn('123</td>',page)
        self.assertNotIn('NASDAQ',page)

    def test_one_level_keeps_fallback(self):
        f=self.f
        b=frame(sample(),f.code)
        f.ingest(b,'REST snapshots')
        b['bid_list'].pop()
        f.ingest(b,'WebSocket')
        self.assertEqual(f.mode,'REST snapshots')
        self.assertIn('lacks multi-level',f.status)
        self.assertTrue(f.fresh())

    def test_loopback(self):
        try:from websockets.sync.server import serve
        except ImportError:self.skipTest("Optional websocket dependency")
        import threading
        f=self.f
        def provider(ws):
            if json.loads(ws.recv())['action']!='auth':return
            ws.send(json.dumps({'ret_code':0,'data':{'session_id':'fixture'}}))
            if json.loads(ws.recv())['order_book']!=[f.code]:return
            msg=sample()
            del msg['data']['exchange']
            bad=sample()
            bad['data']['bid_list'][0]['price']=999
            ws.send(json.dumps(bad))
            for q in [111,222]:
                msg['data']['bid_list'][0]['volume']=q
                ws.send(json.dumps(msg))
            ws.recv(timeout=4)
        with serve(provider,'127.0.0.1',0) as server:
            threading.Thread(target=server.serve_forever,daemon=True).start()
            url='ws://127.0.0.1:%d'%server.socket.getsockname()[1]
            with patch('depth_stream.URL',url):
                worker=threading.Thread(target=f.run,daemon=True)
                worker.start()
                try:
                    for _ in range(100):
                        if f.count==2:break
                        time.sleep(.02)
                    self.assertEqual(f.count,2,f.status)
                    self.assertEqual((f.pushes,f.rejected),(3,1))
                    self.assertIn('222',f.view(None))
                finally:
                    f.stop.set()
                    worker.join(3)

    def test_participant_rows(self):
        from depth_stream import normalize
        book=frame(sample(),self.f.code)
        book['bid_list'] += [dict(price="11.00",volume="25",mpid="ABC"),dict(price=0,volume=0)]
        book['ask_list'] += [dict(price=12,volume=8)]
        canonical=normalize(book)
        self.assertEqual([r['volume'] for r in canonical['bid_list']],[125,100])
        self.assertEqual(canonical['ask_list'][0]['volume'],88)
        self.f.ingest(book,'WebSocket')
        self.assertIn('Receiving depth',self.f.view(None))
