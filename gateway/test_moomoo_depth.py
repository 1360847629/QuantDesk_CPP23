import unittest,time
from unittest.mock import Mock
from datetime import datetime,timezone
from queue import Queue
from moomoo_depth import parse,poll

class TestDepth(unittest.TestCase):
    def setUp(self):
        self.now=time.time()
        ts=datetime.fromtimestamp(self.now,timezone.utc).isoformat()
        self.data=dict(code="US.AAPL",svr_recv_time_bid=ts,svr_recv_time_ask=ts,
                       Bid=[(12,5.,1,{}),(11,7.)],Ask=[(13,6),(14,9)])
    def test_rows(self):
        _,b,a=parse(self.data,"US.AAPL",self.now)
        self.assertEqual((b[-1][2],a[-1][2]),(12,15))
    def test_reject(self):
        for patch in [dict(code="US.AMD"),dict(Bid=[(12,1)]),dict(Ask=[(10,1),(12,2)]),
                      dict(Bid=[(11,1),(12,1)]),dict(Ask=[(13,0),(14,1)]),dict(svr_recv_time_ask="")]:
            with self.assertRaises(ValueError):
                parse({**self.data,**patch},"US.AAPL",self.now)
        with self.assertRaises(ValueError):
            parse(self.data,"US.AAPL",self.now+16)
    def test_connection(self):
        for result in [0,-1]:
            api=Mock(RET_OK=0)
            ctx=api.OpenQuoteContext.return_value
            ctx.subscribe.return_value=(result,None)
            ctx.get_order_book.return_value=(0,self.data)
            stop=Mock()
            stop.is_set.side_effect=[False,True]
            q=Queue()
            poll(api,"US.AAPL",q,stop)
            self.assertIsInstance(q.get_nowait(),str if result else tuple)
            if result:ctx.get_order_book.assert_not_called()
            ctx.close.assert_called_once()
