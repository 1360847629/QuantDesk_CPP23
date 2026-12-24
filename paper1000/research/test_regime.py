import unittest
from research.weekly import rising, trail, DAY, WEEK, replay


class RegimeTests(unittest.TestCase):
    def setUp(self):
        self.t = 3000*WEEK+4*DAY
        self.d = {a:{self.t-3600-i*DAY:200-i for i in range(120)} for a in ("BTC","ETH")}

    def test_filter(self):
        self.d["BTC"][self.t]=1
        self.assertTrue(rising(self.d,self.t,3600))
        self.d["BTC"][self.t-3600]=80
        self.assertFalse(rising(self.d,self.t,3600))

    def test_bounds(self):
        self.assertEqual(trail(self.d,"BTC",self.t,3600),.03)
        self.d["BTC"][self.t-3600]=400
        self.assertEqual(trail(self.d,"BTC",self.t,3600),.10)
        del self.d["BTC"][self.t-3600]
        self.assertIsNone(trail(self.d,"BTC",self.t,3600))
        self.assertFalse(rising(self.d,self.t,3600))

    def test_exit_delay(self):
        times=[self.t+i*3600 for i in range(4)]
        for x in self.d.values():
            x.update(zip(times,[200,192,190,210]))
        self.assertLess(replay(self.d,times,1,3600,True,True)["pnl"],0)
        self.assertGreater(replay(self.d,times,1,3600)["pnl"],0)
