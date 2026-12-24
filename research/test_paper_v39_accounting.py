import unittest
from research.paper_v39_accounting import buy_fill, sell_fill

class AccountingTests(unittest.TestCase):
    def test_buy(self):
        result = buy_fill(10000, 2500, 100, 0, 0)
        self.assertEqual(result["remaining_cash_cents"], 7500)
        self.assertEqual(result["quantity"], "0.25000000")

    def test_fees_require_cash(self):
        with self.assertRaises(ValueError):
            buy_fill(2500, 2500, 100, 10, 0)

    def test_sell_realized(self):
        result = sell_fill("0.1", "0.2", 2000, 120, 0, 0)
        self.assertEqual(result["realized_cents"], 200)
        self.assertEqual(result["remaining_basis_cents"], 1000)

    def test_oversell(self):
        with self.assertRaises(ValueError):
            sell_fill("0.2", "0.1", 1000, 100)

    def test_sell_cap(self):
        with self.assertRaises(ValueError):
            sell_fill("1", "1", 1000, 100)

    def test_full_exit(self):
        result = sell_fill("0.1", "0.1", 1001, 100, 0, 0)
        self.assertEqual(result["remaining_basis_cents"], 0)
        self.assertEqual(result["realized_cents"], -1)
