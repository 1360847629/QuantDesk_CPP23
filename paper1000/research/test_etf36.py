import unittest
import numpy as np
from research import etf36 as e


class Portfolio(unittest.TestCase):
    def setUp(self):
        self.p = np.full((6,9),100.)
        self.x = np.ones((9,8))*.1
        self.x[:,6] = np.arange(9,0,-1)
        self.rows = [(0,2,self.x,None),(2,5,self.x,None)]

    def test_carry(self):
        self.p[2:,:] *= 1.1
        self.p[-1,:] *= 1.2
        r = e.replay(self.p,self.rows,"carry",1)
        self.assertEqual(r["trades"],1)
        self.assertAlmostEqual(r["matched_spy"],r["pnl"])
        self.assertAlmostEqual(e.base.replay(self.p,self.rows,"spy",1)["pnl"],r["pnl"])
        self.assertGreater(r["pnl"],e.base.replay(self.p,self.rows,"momentum",1)["pnl"])

    def test_basket(self):
        target = e.target(self.x,{},"basket",.003)
        self.assertEqual(len(target),3)
        self.assertAlmostEqual(sum(target.values()),25)
        r = e.replay(self.p,self.rows,"basket",1)
        self.assertEqual(r["trades"],3)
        self.assertAlmostEqual(r["pnl"],-r["fees"]-r["slippage"])
        self.assertAlmostEqual(r["pnl"],r["matched_spy"])

    def test_rank_buffer(self):
        self.assertIn(4,e.target(self.x,{4},"basket",.003))
        self.assertNotIn(5,e.target(self.x,{5},"basket",.003))
        self.x[0,5] = -1
        self.assertTrue(all(j>=6 for j in e.target(self.x,{1},"basket",.003)))

    def test_stops(self):
        self.p[1:] = 1
        r = e.replay(self.p,self.rows,"basket",1)
        self.assertEqual(r["daily_stops"],1)
        self.p[3:] = .01
        self.assertTrue(e.replay(self.p,self.rows,"basket",1)["stop"])
