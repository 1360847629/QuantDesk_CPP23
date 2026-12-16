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


class Changes(unittest.TestCase):
    def test_preferences(self):
        import tempfile
        import watchlist as w
        with tempfile.TemporaryDirectory() as d, patch.object(w,'FILE',f.Path(d)/'list.json'), patch.object(w,'catalog',return_value={'AMD':'AMD & Co'}):
            new=w.edit(('SPY',),dict(base=['SPY'],symbol=['amd']))
            w.save(new)
            self.assertEqual(w.load(),('SPY','AMD'))
            self.assertIn('AMD &amp; Co',w.editor(new))
            self.assertEqual(w.edit(new,dict(base=['SPY,AMD'],remove=['SPY'])),('AMD',))
            with self.assertRaises(ValueError):
                w.edit(new,dict(base=['SPY,AMD'],symbol=['BAD']))
            for items in ([],['SPY']*31,['*']):
                with self.assertRaises(ValueError):
                    w.validate(items)

    def test_switch(self):
        class Socket:
            def __init__(self):
                self.held=set()
                self.actions=[]
                self.frames=iter(['connected','authenticated',None,'switch',None,None,'finish'])
            def send(self,data):
                m=json.loads(data)
                if m['action']=='auth':
                    return
                self.actions.append(m['action'])
                if m['action']=='subscribe':
                    self.held.update(m['quotes'])
                else:
                    self.held.difference_update(m['quotes'])
            def recv(self,**kwargs):
                stage=next(self.frames)
                if stage=='switch':
                    f.change(('AMD',))
                    raise TimeoutError()
                if stage=='finish':
                    return json.dumps([dict(T='t',S=s,t='2026-01-01T00:00:00Z',p=101,s=5) for s in ('SPY','AMD')])
                if stage:
                    return json.dumps([dict(T='success',msg=stage)])
                return json.dumps([dict(T='subscription',quotes=list(self.held),trades=list(self.held))])
        with patch.object(f,'WATCH',('SPY',)),patch.object(f,'engine',None),patch.object(f.watchlist,'save'),patch.dict(os.environ,QD_PAPER_KEY_ID='test',QD_PAPER_SECRET_KEY='test'):
            f.configure()
            f.reset('Connecting')
            ws=Socket()
            with self.assertRaises(StopIteration):
                f.session(ws)
            self.assertEqual(ws.actions,['subscribe','unsubscribe','subscribe'])
            self.assertEqual(list(f.trades),['AMD'])
            f.reset('Disconnected')
