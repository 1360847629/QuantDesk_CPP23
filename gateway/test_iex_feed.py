import unittest
import json
import os
from unittest.mock import patch
import dashboard
import iex_feed as f


class Fake:
    def __init__(self):
        self.frames=iter([[dict(T='success',msg=m)] for m in ['connected','authenticated']]+[
            [dict(T='subscription',quotes=f.WATCH,trades=f.WATCH)],
            [dict(T='q',S=s,t='2026-01-01T00:00:00Z',bp=100,ap=102,bs=3,**{'as':1}) for s in f.WATCH]+
            [dict(T='t',S=s,t='2026-01-01T00:00:00Z',p=101,s=5) for s in f.WATCH]])
    def recv(self,**kw):
        return json.dumps(next(self.frames))
    def send(self,data):
        assert json.loads(data)['action'] in ('auth','subscribe')


@unittest.skipUnless(f.Path(f.__file__).with_name('quote_engine.so').exists(),'compile quote_engine first')
class StreamTest(unittest.TestCase):
    def test_session(self):
        f.configure()
        f.reset('Connecting')
        now=f.controls.stamp('2026-01-01T00:00:00Z')
        with patch.dict(os.environ,QD_PAPER_KEY_ID='test',QD_PAPER_SECRET_KEY='test'),patch.object(f.time,'time',return_value=now+.125):
            with self.assertRaises(StopIteration):
                f.session(Fake())
            page=dashboard.live_page()
            for v in ['12/12 quotes','12/12 trades','101.5000','+50.0%','P99.9 125.00 ms','101.00 × 5']:
                self.assertIn(v,page)
        with patch.object(f.time,'time',return_value=now+31):
            self.assertNotIn('101.5000',dashboard.live_page())
        f.reset('Disconnected')
        self.assertFalse(f.quotes or f.trades)
        f.engine=None
