import unittest
from replay393 import DAY, choose, replay, summarize


class WeeklyTests(unittest.TestCase):
    def setUp(self):
        self.bars = {"BTC":list(range(100,129)), "ETH":list(range(100,129))}

    def test_outlier(self):
        self.bars["BTC"] = [100]*28+[150]
        self.assertEqual(choose(self.bars,"steady"),"ETH")

    def test_breadth(self):
        self.bars["ETH"][-1] = 90
        self.assertIsNone(choose(self.bars,"steady"))

    def test_rebound(self):
        self.bars["BTC"][-2:] = [118,120]
        self.assertEqual(choose(self.bars,"pullback"),"BTC")
        self.bars["BTC"][-1] = 117
        self.assertIsNone(choose(self.bars,"pullback"))

    def test_missing(self):
        self.bars["BTC"][13] = float("nan")
        for name in ("steady","pullback","weekly"):
            self.assertIsNone(choose(self.bars,name))

    def test_influence(self):
        r = summarize([(1,-20),(3,40),(4,5)],3)
        self.assertEqual((r["net"],r["without_best"],r["late"]),(25,-15,45))

    def test_delayed_fill(self):
        start = 4*DAY
        decision = start+28*DAY
        bars = {k:{start+i*DAY:v for i,v in enumerate(x)} for k,x in self.bars.items()}
        data = (start,decision+8*DAY,bars)
        self.assertEqual(replay(data,"steady",0,5)["closed"],0)
        for prices in bars.values():
            prices[decision+60] = 128
            prices[decision+120] = 150
        result = replay(data,"steady",0,5)
        self.assertEqual(result["closed"],1)
        self.assertGreater(result["net"],0)
