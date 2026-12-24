import unittest
from portfolio_study import RULES, UNIVERSE, targets, schedule, run
from test_stock_daily import fixture


class PortfolioTests(unittest.TestCase):
    def setUp(self):
        self.h = {s:list(range(100,300)) for s in UNIVERSE}

    def test_selection(self):
        for k in ("XLF","MSFT","QQQ"):
            self.h[k][-1] = 310
        self.assertEqual(targets(self.h)["S3"],"XLF")
        self.assertEqual(targets(self.h)["S4"],"MSFT")
        self.assertEqual(targets(self.h)["S9"],"QQQ")
        self.assertNotEqual(targets(self.h,["AMD"])["S4"],"MSFT")

    def test_downtrend(self):
        for k in self.h:
            self.h[k].reverse()
        self.assertEqual(targets(self.h),dict.fromkeys(RULES))

    def test_factor(self):
        self.h["QUAL"] = [100*1.006**i for i in range(200)]
        self.assertEqual(targets(self.h)["S7"],"QUAL")

    def test_causal(self):
        days,_ = fixture(270)
        days = [str(int(d[:4])-1)+d[4:] for d in days[:260]] + days[:10]
        data = {s:{d:[100+i,100+i] for i,d in enumerate(days)} for s in UNIVERSE}
        original = schedule(data)
        data["AMD"][days[-10]][1] = 2500
        self.assertEqual(original,schedule(data))
        del data["AMD"][days[0]]
        with self.assertRaises(ValueError):
            schedule(data)

    def test_reconcile_and_costs(self):
        days = ["2024-01-02","2024-01-03","2024-01-04"]
        data = {s:{d:[100,100] for d in days} for s in UNIVERSE}
        plan = {days[0]:dict.fromkeys(RULES,"SPY")}
        a = run(data,plan,RULES,start=days[0])
        self.assertEqual(a["net"],sum(p["net"] for p in a["details"].values()))
        self.assertLess(a["net"],0)
        self.assertTrue(all(p["trades"]==1 for p in a["details"].values()))
