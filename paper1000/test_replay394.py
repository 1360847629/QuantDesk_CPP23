import unittest
from replay394 import Bar, DAY, HOUR, aggregate, score, replay


class TestVolume(unittest.TestCase):
    def setUp(self):
        self.bars = [Bar(100,99.8,100.2,100,10)]*24
        self.event = Bar(100,97,101,99,25)

    def test_complete_hours(self):
        rows = [(i*60,99,101,100,100,2) for i in range(60)]
        self.assertEqual(aggregate(rows).volume,120)
        self.assertIsNone(aggregate(rows[1:]))
        self.assertIsNone(aggregate(rows[:30]+rows[29:59]))

    def test_confirmation(self):
        hist = self.bars+[self.event]
        self.assertIsNotNone(score(hist,0))
        self.assertIsNone(score(hist,1))
        self.assertIsNone(score(hist+[Bar(99,96,101,100,20)],1))
        self.assertIsNotNone(score(hist+[Bar(99,98,101,100,20)],1))

    def test_relative_floor(self):
        self.assertIsNone(score(self.bars+[self.event],0,True))
        bounce = Bar(100,99,101,100,25)
        self.assertIsNotNone(score(self.bars+[bounce],0,True))
        self.assertIsNone(score(self.bars+[bounce],0,False))
        self.assertIsNone(score(self.bars+[bounce._replace(volume=10)],0,True))

    def test_stale_data(self):
        self.assertIsNone(score([None]+self.bars[1:]+[self.event],0))

    def test_fill_timing_and_costs(self):
        quotes = {HOUR:100,HOUR+60:100,HOUR+120:104}
        data = (0,2*DAY,{"BTC":quotes},{})
        signals = [(HOUR,"BTC")]
        report = replay(data,signals)
        self.assertEqual(report["closed"],1)
        self.assertEqual(report["without_best"],0)
        self.assertGreater(report["fees"],0)
        self.assertLess(report["net"],40)
        self.assertEqual(replay(data,signals,delay=2)["closed"],0)
        del quotes[HOUR+60]
        self.assertEqual(replay(data,signals)["closed"],0)

    def test_reject_unclosed_position(self):
        with self.assertRaises(ValueError):
            replay((0,2*DAY,{"BTC":{HOUR:100,HOUR+60:100}},{}),[(HOUR,"BTC")])
