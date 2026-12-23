import unittest
from research.weekly import DAY, WEEK, leader, replay
import simulator as sim


class Weekly(unittest.TestCase):
    def setUp(self):
        self.t = 3000*WEEK + 4*DAY
        self.d = {a: {self.t-60: 110 if a == "BTC" else 101,
                      self.t-WEEK-60: 100, self.t-30*DAY-60: 99,
                      self.t: 110, self.t+60: 110, self.t+120: 110}
                  for a in sim.ASSETS}

    def test_causal(self):
        self.d["ETH"][self.t] = 999
        self.assertEqual(leader(self.d, self.t), "BTC")
        del self.d["ETH"][self.t-WEEK-60]
        self.assertIsNone(leader(self.d, self.t))

    def test_flat_market_cost_and_close(self):
        times = [self.t, self.t+60, self.t+120]
        a, b = [replay(self.d, times, m) for m in (1, 2)]
        self.assertEqual(a["closed"], 1)
        self.assertEqual(a["fills"], 2)
        self.assertLess(b["pnl"], a["pnl"])
        self.assertLess(a["pnl"], 0)
        self.assertAlmostEqual(sim.FEE, .001)

    def test_trail_executes_next_bar(self):
        self.d["BTC"][self.t+60] = 100
        self.d["BTC"][self.t+120] = 99
        for d in self.d.values():
            d[self.t+180] = 130
        result = replay(self.d, [self.t+i*60 for i in range(4)], 1)
        self.assertTrue(-3 < result["pnl"] < -2)
        self.assertEqual(result["closed"], 1)
