import unittest
from research.paper_v39_loss import entry_allowed, record_realized_loss

class LossTests(unittest.TestCase):
    def test_threshold(self):
        self.assertTrue(entry_allowed("a", {"a":2499}, set()))
        self.assertFalse(entry_allowed("a", {"a":2500}, set()))

    def test_missing_history(self):
        self.assertFalse(entry_allowed("a", {}, set()))

    def test_stopped(self):
        self.assertFalse(entry_allowed("a", {"a":0}, {"a"}))

    def test_no_reset_on_profit(self):
        self.assertEqual(record_realized_loss(2000, 500), 2000)

    def test_accumulate(self):
        self.assertEqual(record_realized_loss(2000, -500), 2500)
