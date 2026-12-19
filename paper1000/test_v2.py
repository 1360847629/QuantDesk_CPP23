import unittest
import simulator as m
import v2


class Shadow(unittest.TestCase):
    def setUp(self):
        self.a,self.b = m.ledger(":memory:"),m.ledger(":memory:")
        self.state = m.read(self.b)
        self.up = [100+i*.05 for i in range(21)]
        self.dip = [100,100.1]*10+[99.4]

    def test_signals(self):
        def pick(prices):
            return v2.decide(prices,self.state,'BTC',2000,.003)[0]
        self.assertEqual(pick(self.up),'momentum')
        self.assertEqual(pick(self.dip),'reversion')
        self.assertEqual(pick([100]*20+[99.8]),'hold')
        self.assertEqual(pick(self.up[::-1]),'hold')
        self.assertEqual(pick([100,110]*10+[115]),'hold')
        self.state['last_exit']={'BTC':1500}
        self.assertEqual(pick(self.up),'hold')

    def test_hold_and_stop(self):
        self.state['positions']['BTC']=dict(cost=100,qty=1,entered=1800,strategy='momentum')
        self.assertEqual(v2.decide(self.dip,self.state,'BTC',2000,.003)[0],'hold')
        self.assertEqual(v2.decide(self.dip,self.state,'BTC',2500,.003)[0],'sell')
        self.assertEqual(v2.decide([100]*20+[98],self.state,'BTC',2000,.003)[0],'sell')

    def test_independent_and_no_lookahead(self):
        data = {a:dict(zip(range(60,1321,60),self.up+[96])) for a in m.ASSETS}
        for _ in range(2):
            m.process(self.a,data,1321,shadow=self.b)
        for db in (self.a,self.b):
            self.assertEqual(m.read(db)['fills'],2)
        m.step(self.b,1380,dict.fromkeys(m.ASSETS,80),dict.fromkeys(m.ASSETS,'hold'),{})
        self.assertEqual(m.read(self.b)['stop'],'cumulative')
        self.assertFalse(m.read(self.a)['stop'])
        self.assertEqual(v2.metrics(m.read(self.b))['closed'],2)

    def test_size(self):
        _,info = v2.decide([100,100.2]*10+[100],self.state,'ETH',2000,.003)
        self.assertTrue(0<info['budget']<200)
