import unittest
from replay394 import Bar
from replay397 import DAY, HOUR, Trend, setup, eligible, simulate, study


class TrendTests(unittest.TestCase):
    def setUp(self):
        self.t = 100*HOUR
        self.bars = {self.t-i*HOUR:Bar(100,99,101,100,1) for i in range(72)}
        self.bars[self.t] = Bar(100,99,104,103,1)

    def test_completed_history(self):
        original = setup(self.bars,self.t,5)
        self.assertEqual(original[1],.05)
        self.bars[self.t+HOUR] = Bar(100,1,101,1,1)
        self.assertEqual(original,setup(self.bars,self.t,5))
        del self.bars[self.t-HOUR]
        self.assertIsNone(setup(self.bars,self.t,5))

    def test_cost_and_trend(self):
        self.bars[self.t] = Bar(100,99,102,101.15,1)
        self.assertTrue(setup(self.bars,self.t,5))
        self.assertIsNone(setup(self.bars,self.t,10))
        self.bars[self.t] = Bar(100,98,101,98,1)
        self.assertIsNone(setup(self.bars,self.t,5))

    def test_trailing_and_time(self):
        p=dict(entry=100,entered=1,target=.03)
        self.assertFalse(Trend.exit_due(p,2,110))
        self.assertTrue(Trend.exit_due(p,3,106))
        self.assertTrue(Trend.exit_due(p,3*DAY+1,120))

    def test_screen(self):
        self.assertFalse(eligible(dict(closed=9,without_best=5)))
        self.assertFalse(eligible(dict(closed=10,without_best=0)))
        self.assertTrue(eligible(dict(closed=10,without_best=1)))
        with self.assertRaises(ValueError):
            study((0,10),(9,20))

    def test_delayed_fill(self):
        t=self.t
        prices={t:1,t+60:100,t+120:94}
        data=(t-1,t+4*DAY,{"BTC":prices},{})
        def run(**options):
            return simulate(data,[(t,"BTC",.03)],5,60,**options)
        self.assertLess(run()["net"],0)
        self.assertEqual(run()["closed"],1)
        self.assertEqual(run(enabled=set())["closed"],0)
        self.assertEqual(run(end=t+DAY)["closed"],0)
        del prices[t+60]
        self.assertEqual(run()["missed_entries"],1)

    def test_loss_stop(self):
        t=self.t
        seq = [(t+i*DAY,"BTC",.03) for i in range(8)]
        prices = {s+dt:px for s,_,_ in seq for dt,px in ((60,100),(120,1))}
        r=simulate((t-1,t+12*DAY,{"BTC":prices},{}),seq,5,60)
        self.assertGreaterEqual(r["net"],-2500)
        self.assertLess(r["closed"],8)
        self.assertGreater(r["closed"],0)
