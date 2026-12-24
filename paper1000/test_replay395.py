import unittest
from replay395 import Bar, HOUR, breadth, compare


class BreadthTests(unittest.TestCase):
    def setUp(self):
        self.t = 168*HOUR
        self.hours = {k:{i*HOUR:Bar(100,95,105,100,20) for i in range(1,169)}
                      for k in ("BTC","ETH")}

    def test_both_below(self):
        for s in self.hours.values():
            s[self.t]=Bar(100,95,105,96,40)
        self.assertIs(breadth(self.hours,self.t),False)
        self.hours["ETH"][self.t]=Bar(100,95,105,101,40)
        self.assertIs(breadth(self.hours,self.t),True)

    def test_no_future(self):
        self.hours["BTC"][self.t+HOUR]=Bar(100,99,999,999,20)
        self.assertIs(breadth(self.hours,self.t),True)
        del self.hours["ETH"][self.t]
        self.assertIsNone(breadth(self.hours,self.t))

    def test_insufficient(self):
        for i in range(1,10):
            del self.hours["BTC"][i*HOUR]
        self.assertIsNone(breadth(self.hours,self.t))

    def test_empty(self):
        result=list(compare((0,self.t,{},self.hours),[1,5]))
        self.assertEqual(len(result),12)
        self.assertTrue(all(r["net"]==0 and r["closed"]==0 for r in result))

    def test_entry_quote_cannot_trigger_exit(self):
        from replay394 import replay, DAY
        t = self.t
        data = (0,t+2*DAY,{"BTC":{t:100,t+300:97}},self.hours)
        r = replay(data,[(t,"BTC")],entry_prices={"BTC":{t+60:100,t+120:110}})
        self.assertEqual(r["closed"],1)
        self.assertLess(r["net"],0)
