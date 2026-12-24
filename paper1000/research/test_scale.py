import unittest
from research.weekly import DAY, WEEK, replay


class Sizing(unittest.TestCase):
    def setUp(self):
        self.t = 3000*WEEK+4*DAY
        self.times = [self.t,self.t+3600]
        self.data = {a:{self.t-3600-i*DAY:200-i for i in range(120)} for a in ("BTC","ETH")}
        for x in self.data.values():
            x.update(dict.fromkeys(self.times,200))

    def run_mode(self, regime=False, scaled=False):
        return replay(self.data,self.times,1,3600,regime,True,scaled)

    def test_strong(self):
        self.assertEqual(self.run_mode(True),self.run_mode(scaled=True))
        self.assertEqual(self.run_mode(True)["closed"],1)

    def test_weak(self):
        self.data["BTC"][self.t-3600-119*DAY] = 5000
        self.assertEqual(self.run_mode(True)["closed"],0)
        self.assertAlmostEqual(self.run_mode(scaled=True)["fees"],self.run_mode()["fees"]/2)
        self.assertEqual(self.run_mode(scaled=True)["closed"],1)

    def test_missing(self):
        del self.data["BTC"][self.t-3600-119*DAY]
        self.assertEqual(self.run_mode(scaled=True)["closed"],0)
