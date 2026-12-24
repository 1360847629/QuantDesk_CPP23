import unittest
import numpy as np
from research import etf36 as e


class Dynamic(unittest.TestCase):
    def setUp(self):
        self.x = np.ones((9,8))*.1
        self.p = np.full((6,9),100.)
        self.rows = [(0,2,self.x,None),(2,5,self.x.copy(),None)]

    def test_levels(self):
        for trend,momentum,count in [(1,1,3),(-1,1,2),(1,-1,2),(-1,-1,1)]:
            self.x[0,5],self.x[0,2] = trend,momentum
            picks = e.target(self.x,{},"dynamic",.003)
            self.assertEqual(sum(v for k,v in picks.items() if k>=9),6.25*count)
            self.assertLessEqual(sum(picks.values()),25.000001)

    def test_fixed_control_and_carry(self):
        self.p[1:,0] = 125
        for m in (1,2):
            dynamic = e.replay(self.p,self.rows,"dynamic",m)
            self.assertEqual(dynamic,e.replay(self.p,self.rows,"fixed75",m))
            self.assertEqual(dynamic["trades"],6)
            self.assertAlmostEqual(dynamic["pnl"],.75*e.replay(self.p,self.rows,"passive",m)["pnl"]
                                   +.25*e.replay(self.p,self.rows,"basket",m)["pnl"])

    def test_reduce_after_weak_review(self):
        self.x[1:,5] = -1
        self.x[0,2] = .001  # positive but below rotation entry hurdle
        self.rows[1][2][:] = -1
        self.p[2,0] = 110
        self.p[-1,0] = 80
        r = e.replay(self.p,self.rows,"dynamic",1)
        self.assertEqual(r["trades"],3)
        self.assertAlmostEqual(r["pnl"]+r["fees"]+r["slippage"],0,places=7)
        self.assertGreater(r["pnl"],e.replay(self.p,self.rows,"fixed75",1)["pnl"])

    def test_halt(self):
        self.p[1:,:] = 1.
        self.p[3:,:] = .01
        r = e.replay(self.p,self.rows,"dynamic",1)
        self.assertTrue(r["stop"])
