import unittest
from replay394 import Bar
from replay398 import choose, select, simulate, study, DAY, HOUR, Policy


def bar(x):
    return Bar(x,x,x,x,1)


class RotationTests(unittest.TestCase):
    def setUp(self):
        self.t = 40*DAY
        self.hours = {k:{self.t-i*HOUR:bar(100+(i%2 if k=="BTC" else 0))
                         for i in range(721)} for k in ("BTC","ETH")}

    def test_direction_and_no_future(self):
        self.hours["BTC"][self.t] = bar(110)
        expected = {"ratio":"ETH","strength":"BTC"}
        self.assertEqual(choose(self.hours,self.t),expected)
        self.hours["BTC"][self.t+HOUR] = bar(1)
        self.assertEqual(choose(self.hours,self.t),expected)
        self.hours["BTC"][self.t] = bar(80)
        self.assertEqual(choose(self.hours,self.t),{"ratio":"BTC"})

    def test_missing(self):
        del self.hours["ETH"][self.t]
        self.assertEqual(choose(self.hours,self.t),{})

    def test_screen(self):
        rows = [dict(rule="ratio_7",closed=9,without_best=100),
                dict(rule="strength_7",closed=10,without_best=0)]
        self.assertIsNone(select(rows))
        rows[1]["without_best"]=1
        self.assertEqual(select(rows),"strength_7")

    def test_overlap(self):
        with self.assertRaises(ValueError):
            study((1,10),(9,12))

    def test_delayed_order_and_cutoff(self):
        t=self.t
        prices={t:1,t+60:100,t+120:85}
        data=(t-1,t+20*DAY,{"BTC":prices},{})
        events=[(t,{"strength":"BTC"})]
        def run(**options):
            return simulate(data,events,"strength_7",step=60,**options)
        self.assertLess(run()["net"],0)
        self.assertEqual(run()["closed"],1)
        self.assertEqual(run(cut=t+7*DAY)["closed"],0)
        del prices[t+60]
        self.assertEqual(run()["missed_entries"],1)

    def test_horizon(self):
        p=dict(entered=1,target=1+14*DAY,entry=100)
        self.assertFalse(Policy.exit_due(p,1+7*DAY,100))
        self.assertTrue(Policy.exit_due(p,1+14*DAY,100))
        self.assertTrue(Policy.exit_due(p,2,90))

    def test_gross_limit(self):
        seq=[(self.t+i*DAY,{"ratio":"BTC"}) for i in range(8)]
        prices={t+dt:px for t,_ in seq for dt,px in ((60,100),(120,1))}
        r=simulate((self.t-1,self.t+20*DAY,{"BTC":prices},{}),seq,"ratio_7",step=60)
        self.assertTrue(0<r["closed"]<8)
        self.assertLessEqual(r["gross_loss"],2500)
