"""Synthetic test fixtures only; not actual market data."""
import unittest
from moomoo_depth import book_metrics

def snapshot(bids, asks, timestamp=990000):
    return {"books":[{"exchange":"TEST","bid_list":[{"price":p,"volume":v} for p,v in bids],"ask_list":[{"price":p,"volume":v} for p,v in asks],"exchange_data_time_ms":timestamp}]}

class MetricsTests(unittest.TestCase):
    def test_depth(self):
        m=book_metrics(snapshot([(99,20),(98,10)],[(101,10),(102,10)]),now=1000)[0]
        self.assertEqual(m["mid_price"],100)
        self.assertEqual(m["spread"],2)
        self.assertAlmostEqual(m["volume_imbalance"],0.2)
        self.assertTrue(m["multi_level"])
        self.assertEqual(m["timestamp_status"],"recent")
    def test_stale(self):
        self.assertEqual(book_metrics(snapshot([(99,1)],[(101,1)],900000),now=1000)[0]["timestamp_status"],"stale")
    def test_future(self):
        self.assertEqual(book_metrics(snapshot([],[],1010000),now=1000)[0]["timestamp_status"],"unknown")
    def test_empty(self):
        self.assertIsNone(book_metrics(snapshot([],[(101,1)]),now=1000)[0]["mid_price"])
    def test_crossed(self):
        self.assertIsNone(book_metrics(snapshot([(102,1)],[(101,1)]),now=1000)[0]["spread"])
    def test_invalid(self):
        with self.assertRaises(ValueError):
            book_metrics(snapshot([(99,-1)],[]),now=1000)

if __name__=="__main__":
    unittest.main()
