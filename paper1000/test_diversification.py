import unittest
from portfolio_study import run
from diversification import ranked


class DiversificationTests(unittest.TestCase):
    def test_rank(self):
        h = {k:[100]*199+[p] for k,p in (("SPY",105),("A",108),("B",110),("C",104))}
        self.assertEqual(ranked(h,["A","B","C"]),("B","A"))
        self.assertEqual(ranked(h,["A","C"]),("A",))
        self.assertEqual(ranked(h,["C"]),())

    def test_split_budget(self):
        days=["2024-01-02","2024-01-03"]
        d={k:{day:[100,100] for day in days} for k in ("SPY","A","B")}
        p={days[0]:{"S4":"A","leaders":("A","B")}}
        single=run(d,p,["S4"],half=True)
        double=run(d,p,["S4"],split=True)
        self.assertEqual(double["details"]["S4"]["trades"],2)
        self.assertEqual(double["net"],2*single["net"])

    def test_stop_fills_next_open(self):
        days=["2024-01-02","2024-01-03","2024-02-01","2024-02-02"]
        d={k:dict(zip(days,[(100,110),(110,90),(80,150),(150,150)])) for k in ("SPY","A")}
        plan={day:{"S4":"A"} for day in days[::2]}
        stopped=run(d,plan,["S4"],trail=True)
        self.assertEqual(stopped["details"]["S4"]["trades"],1)
        self.assertLess(stopped["net"],-90)
        self.assertGreater(run(d,plan,["S4"])["net"],0)
