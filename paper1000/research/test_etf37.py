import unittest
import numpy as np
from research import etf36 as e


class Hybrid(unittest.TestCase):
    def setUp(self):
        self.p = np.full((6,9),100.)
        self.x = np.ones((9,8))*.1
        self.x[:,6] = np.arange(9,0,-1)
        self.rows = [(0,2,self.x,None),(2,5,self.x,None)]

    def test_budget(self):
        picks = e.target(self.x,{},"hybrid",.003)
        self.assertAlmostEqual(sum(picks.values()),25)
        self.assertEqual(picks[9],12.5)
        self.assertIn(0,picks)

    def test_components(self):
        self.p[1:,0] = 120
        self.p[2:,1] = 88
        second = self.x.copy()
        second[2,6] = -1
        self.rows[1] = (2,5,second,None)
        for m in (1,2):
            b,h,s = [e.replay(self.p,self.rows,mode,m) for mode in ("basket","hybrid","passive")]
            for k in ("fees","slippage","pnl","avg_invested"):
                self.assertAlmostEqual(h[k],(b[k]+s[k])/2)
            self.assertEqual(h["trades"],b["trades"]+1)

    def test_retains_core(self):
        self.x[:,5] = -1
        self.p[2:,0] = 80
        self.p[5,0] = 140
        r = e.replay(self.p,self.rows,"hybrid",1)
        self.assertEqual(r["trades"],1)
        self.assertGreater(r["pnl"],4.9)

    def test_shared_stop(self):
        self.p[1:,:] = 1.
        r = e.replay(self.p,self.rows,"hybrid",1)
        self.assertEqual(r["daily_stops"],1)
        self.assertLess(r["pnl"],-24)
