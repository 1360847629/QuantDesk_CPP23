import unittest
from crypto392 import DAY, pick, select, Policy
from replay392 import schedule, hourly


class ResearchTests(unittest.TestCase):
    def test_excludes_current_and_future(self):
        history = {"weekly":[(i*DAY,4) for i in (30,40,50,60,90,91)]}
        plan = schedule(history,0,130*DAY)
        self.assertIsNone(plan[90*DAY])
        self.assertEqual(plan[120*DAY],"weekly")

    def test_outlier(self):
        self.assertIsNone(select({"momentum":[100,-5,-6,-7,-8]}))

    def test_weekly_breadth(self):
        bars={"BTC":list(range(100,129)), "ETH":list(range(50,79))}
        self.assertEqual(pick(bars,"weekly"),"ETH")
        bars["BTC"][-1]=100
        self.assertIsNone(pick(bars,"weekly"))

    def test_history_cutoff(self):
        d={i*3600:100+i for i in range(74)}
        bars=hourly({"BTC":d,"ETH":d},72*3600)
        self.assertEqual(bars["ETH"][-1],172)
        del d[3600]
        self.assertIsNone(pick(hourly({"BTC":d,"ETH":d},72*3600),"momentum"))

    def test_cost_boundary(self):
        intent=("weekly",100)
        self.assertIsNone(Policy.entry(intent,60,99.9,100.1,997))
        self.assertIsNone(Policy.entry(intent,60,100,100,499))
        self.assertEqual(Policy.entry(intent,60,99.95,100.05,997)[0],"momentum")

    def test_trail(self):
        p=dict(weekly=True,entry=100,target=115,entered=60)
        self.assertFalse(Policy.exit_due(p,120,110))
        self.assertTrue(Policy.exit_due(p,180,103))
