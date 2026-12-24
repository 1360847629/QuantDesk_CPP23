import unittest
from research.paper_v39 import signal

class SignalTests(unittest.TestCase):
    def test_flat(self):
        self.assertEqual(signal([100.0]*61), ("hold","no_signal"))
    def test_insufficient(self):
        self.assertEqual(signal([100.0]*60), ("hold","invalid_or_insufficient_data"))
    def test_invalid(self):
        self.assertEqual(signal([100.0]*60+[float("nan")]), ("hold","invalid_or_insufficient_data"))
    def test_momentum(self):
        self.assertEqual(signal([100+i*.2 for i in range(61)]), ("entry_candidate","momentum"))
    def test_exit(self):
        self.assertEqual(signal([100-i*.2 for i in range(61)], True), ("exit","trend_reversal"))
