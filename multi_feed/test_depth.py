import unittest
from binance_book import Depth

class DepthTests(unittest.TestCase):
    def setUp(self):
        self.book=Depth()
        self.book.snapshot({"lastUpdateId":10,"bids":[["100","2"]],"asks":[["101","3"]]})
    def event(self,first,last):
        return {"U":first,"u":last,"s":"BTCUSDT","b":[["100","4"]],"a":[]}
    def test_old(self):
        self.assertIsNone(self.book.apply(self.event(9,10)))
    def test_overlap(self):
        self.assertEqual(self.book.apply(self.event(10,12))["bid_size"],"4")
        self.assertEqual(self.book.seq,12)
    def test_gap(self):
        with self.assertRaises(ValueError): self.book.apply(self.event(12,13))
        self.assertIsNone(self.book.seq)
    def test_delete(self):
        e=self.event(11,11)
        e["b"]=[["100","0"],["99","1"]]
        self.assertEqual(self.book.apply(e)["bid"],"99")
if __name__=="__main__": unittest.main()
