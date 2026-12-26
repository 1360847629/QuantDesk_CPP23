import unittest
from s4_s7 import select, signals
from portfolio_bars import UNIVERSE


class SelectionTests(unittest.TestCase):
    def test_scaling_changes_winner(self):
        h = {"SPY": [100]*200, "A": [100]*199+[170],
             "B": [100]*137 + list(range(101, 164))}
        self.assertEqual(select(h, "AB", "S4", "original"), "A")
        self.assertEqual(select(h, "AB", "S4", "scaled"), "B")
        h["SPY"][-1] = 170
        self.assertIsNone(select(h, "AB", "S4", "scaled"))

    def test_skip_recent_spike(self):
        h = {"A": [100]*199+[110]}
        self.assertIsNone(select(h, "A", "S7", "skip"))
        self.assertEqual(select(h, "A", "S7", "original"), "A")

    def test_below_trend(self):
        h = {"SPY": [100]*200, "A": [200]*70+[100]*129+[105]}
        for rule in ("S4", "S7"):
            self.assertIsNone(select(h, "A", rule, "trend"))

    def test_execution_day_is_unseen(self):
        data = {k: {f"2017-{i//20+1:02}-{i%20+1:02}": [100, 100]
                    for i in range(220)} for k in UNIVERSE}
        for bars in data.values():
            bars["2018-01-02"] = [100, 150]
        for variant in ("scaled", "trend"):
            plan = signals(data, variant, "skip" if variant == "scaled" else variant)
            for rule in ("S4", "S7"):
                self.assertIsNone(plan["2018-01-02"][rule])
