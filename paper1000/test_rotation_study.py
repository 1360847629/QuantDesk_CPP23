import unittest
from rotation_study import strength, factor, paired
from portfolio_bars import UNIVERSE, FACTORS
from portfolio_study import schedule
from datetime import date, timedelta


class TestRotation(unittest.TestCase):
    def test_two_horizons(self):
        h={"SPY":[100]*200,"AMD":[100]*199+[110]}
        self.assertEqual(strength(h,["AMD"]),"AMD")
        h["AMD"][-127]=115
        self.assertIsNone(strength(h,["AMD"]))

    def test_retention(self):
        h={s:[100]*199+[110] for s in FACTORS}
        self.assertEqual(factor(h,"VLUE"),"VLUE")
        h["VLUE"][-1]=99
        self.assertNotEqual(factor(h,"VLUE"),"VLUE")

    def test_no_leak_or_state_carry(self):
        dates=[(date(2017,1,1)+timedelta(days=i)).isoformat() for i in range(420)]
        data={s:{d:[100,100] for d in dates} for s in UNIVERSE}
        original=dict(paired(data))
        self.assertEqual(original["base"],schedule(data))
        data["TSLA"]["2018-01-01"]=[200,200]
        for k,plan in paired(data):
            self.assertEqual(original[k]["2018-01-01"],plan["2018-01-01"])
