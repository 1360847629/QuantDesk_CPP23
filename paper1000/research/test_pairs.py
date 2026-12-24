import math
import unittest
from unittest.mock import patch
from research import pairs as p


class PairTests(unittest.TestCase):
    def setUp(self):
        self.t = 20000*p.DAY
        self.times = [self.t+i*3600 for i in range(3)]
        self.data = {a:dict.fromkeys(self.times,100.) for a in ("BTC","ETH")}

    def test_fixed_signals(self):
        for i in range(32):
            k = self.t-3600-i*p.DAY
            self.data["ETH"][k] = 100
            self.data["BTC"][k] = 100*math.exp([.015,.03][i] if i<2 else (-1)**i*.01)
        self.data["BTC"][self.t] = 500
        self.assertEqual(p.signal(self.data,self.t,3600)[0],-1)
        self.assertEqual(p.signal(dict(BTC=self.data["ETH"],ETH=self.data["BTC"]),self.t,3600)[0],1)
        del self.data["ETH"][self.t-3600]
        self.assertEqual(p.signal(self.data,self.t,3600)[0],0)

    @patch.object(p,"signal",return_value=(1,1))
    def test_costs_and_neutrality(self,_):
        for a in self.data:
            self.data[a][self.times[-1]]=110
        for m in (1,2):
            r=p.replay(self.data,self.times,3600,m)
            self.assertEqual(r["closed"],1)
            self.assertAlmostEqual(r["borrow"],12.5*.1*m*2/8760)
            self.assertAlmostEqual(r["pnl"],-r["fees"]-r["slippage"]-r["borrow"])
            self.assertAlmostEqual(r["fees"],52.5*.001*m)

    @patch.object(p,"signal",return_value=(1,1))
    def test_stop_and_gap_risk(self,_):
        self.data["ETH"][self.times[1]]=400
        r=p.replay(self.data,self.times,3600,1)
        self.assertEqual(r["stop"],"cumulative")
        self.assertEqual(r["closed"],1)
        self.assertLess(r["pnl"],-25)

    def test_flat(self):
        self.assertEqual(p.replay(self.data,self.times,3600,1)["pnl"],0)
