import unittest
from decimal import Decimal
from normalize import quote,CrossVenue

class NormalizeTests(unittest.TestCase):
    def test_spread(self):
        c=CrossVenue()
        c.update(quote("COINBASE","BTC-USD",99,100,2,3,10))
        c.update(quote("KRAKEN","BTC/USD",101,102,1,4,10))
        s=c.spread("BTC-USD",now=11)
        self.assertEqual(s["gross_spread"],Decimal(1))
        self.assertEqual(s["displayed_size"],Decimal(1))
        self.assertEqual(s["gross_bps"],Decimal(100))
        self.assertIsNone(c.spread("BTC-USD",now=13))
        c.reset("KRAKEN")
        self.assertIsNone(c.spread("BTC-USD",now=11))
    def test_currency(self):
        c=CrossVenue()
        c.update(quote("COINBASE","BTC-USD",99,100,2,3,10))
        c.update(quote("BINANCEUS","BTCUSDT",101,102,1,4,10))
        self.assertIsNone(c.spread("BTC-USD",now=11))
    def test_invalid(self):
        for b,a in [(101,100),(0,100),("NaN",100)]:
            with self.assertRaises(ValueError): quote("X","BTC-USD",b,a,1,1)
if __name__=="__main__": unittest.main()
