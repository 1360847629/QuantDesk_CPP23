import unittest

from s4_profit import METHODS, leader, penalty


class S4ProfitTests(unittest.TestCase):
    def setUp(self):
        self.h = {"SPY": [100]*200, "A": [100]*199+[110], "B": [100]*199+[109.5]}

    def test_hold_band_and_exit(self):
        for name in "AB":
            self.h[name][-30] = 120
        for method in ("hold", "trend_hold"):
            self.assertEqual(leader(self.h, "AB", method, "B"), "B")
            self.assertEqual(leader(self.h, "AB", method), "A")
            self.assertEqual(leader(self.h, "A", method, "B"), "A")
        self.h["B"][-1] = 108
        self.assertEqual(leader(self.h, "AB", "trend_hold", "B"), "A")

    def test_ineligible_prior(self):
        self.h["B"][:100] = [150]*100
        self.assertEqual(leader(self.h, "AB", "trend_hold", "B"), "A")
        self.h["SPY"][-1] = 110
        for method in METHODS:
            self.assertIsNone(leader(self.h, "AB", method, "B"))

    def test_downside_excludes_positive_return(self):
        self.assertEqual(penalty(self.h["A"], "downside"), .01)
        self.h["A"][-1] = 90
        self.assertAlmostEqual(penalty(self.h["A"], "downside"), .2)
