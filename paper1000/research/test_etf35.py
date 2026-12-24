import unittest
import numpy as np
from research import etf35 as e


class ETF(unittest.TestCase):
    def setUp(self):
        self.p = np.tile(np.linspace(100,150,300)[:,None],(1,9))
        self.x = e.features(self.p,252)

    def test_no_future(self):
        self.p[253:] *= 5
        np.testing.assert_equal(e.features(self.p,252),self.x)

    def test_cost_gate(self):
        self.assertIsNone(e.choose(self.x,np.zeros(9),.003))
        self.assertLessEqual(e.choose(self.x,np.ones(9),.003)[1],25)
        self.x[0,5] = -1
        self.assertGreaterEqual(e.choose(self.x,None,.003)[0],6)

    def test_friction(self):
        self.p[:] = 1
        rows = [(253,270,self.x,np.ones(9))]
        r = e.replay(self.p,rows,"ml",1)
        self.assertAlmostEqual(r["pnl"],-r["fees"]-r["slippage"])
        self.assertLess(e.replay(self.p,rows,"ml",2)["pnl"],r["pnl"])

    def test_gap(self):
        self.p[254:] = .01
        r = e.replay(self.p,[(253,270,self.x,np.ones(9))],"ml",1)
        self.assertEqual(r["stop"],"daily")

    def test_training_cutoff(self):
        import datetime as dt
        dates = [(dt.date(2006,1,1)+dt.timedelta(days=i)).isoformat() for i in range(2640)]
        p = np.exp(np.random.default_rng(42).normal(0,.01,(len(dates),9)).cumsum(0))
        first = e.decisions(dates,p)[0]
        p[first[0]:] *= 2
        np.testing.assert_allclose(first[3], e.decisions(dates,p)[0][3])
