import unittest
from research.paper_v39_risk import LedgerSnapshot, check_entry

class RiskTests(unittest.TestCase):
    def check(self, cash=100000, pnl=0, daily=0, amount=2500, fee=10, verified=True, fresh=True):
        return check_entry(LedgerSnapshot(cash, pnl, daily, verified), amount, fee, fresh_quote=fresh)

    def test_valid_precheck(self):
        self.assertEqual(self.check(), (True, "precheck_only"))

    def test_unverified_ledger(self):
        self.assertFalse(self.check(verified=False)[0])

    def test_stale_quote(self):
        self.assertFalse(self.check(fresh=False)[0])

    def test_order_cap(self):
        self.assertFalse(self.check(amount=2501)[0])

    def test_strategy_stop(self):
        self.assertFalse(self.check(pnl=-2500)[0])

    def test_daily_stop(self):
        self.assertFalse(self.check(daily=-2000)[0])

    def test_cash_includes_fees(self):
        self.assertFalse(self.check(cash=2509)[0])

    def test_invalid_amounts(self):
        for amount in (0, -1, True, 25.0):
            self.assertFalse(self.check(amount=amount)[0])
        self.assertFalse(self.check(fee=-1)[0])

if __name__ == "__main__":
    unittest.main()
