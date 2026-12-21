import unittest
from unittest.mock import patch
from research import v3
import simulator as sim


class StrategyTests(unittest.TestCase):
    def setUp(self):
        self.up = [100+i*.04 for i in range(21)]
        self.dip = [100]*19+[99.3,99.5]
        self.s = dict(positions={},equity=1000,stop="")

    def decision(self, prices, cost=.003):
        return v3.decide(prices,self.s,"BTC",3600,cost)

    def test_entry_confirmation_and_cost(self):
        self.assertEqual(self.decision(self.dip)[0],"reversion")
        self.assertEqual(self.decision(self.dip[:-1]+[99.2])[0],"hold")
        self.assertEqual(self.decision(self.dip,.006)[0],"hold")
        self.assertEqual(self.decision(self.up)[0],"momentum")
        self.assertEqual(self.decision([100]*20+[101])[0],"hold")

    def test_exits(self):
        p = dict(cost=100,qty=1,entered=3500,strategy="momentum")
        self.s["positions"]["BTC"]=p
        self.assertEqual(self.decision([100]*21)[0],"hold")
        self.assertEqual(self.decision([100]*20+[99])[0],"sell")
        p["entered"]=900
        self.assertEqual(self.decision([100]*21)[0],"sell")
        p.update(entered=3500,strategy="reversion")
        self.assertEqual(self.decision([100]*21)[0],"sell")

    def test_limits(self):
        self.assertLessEqual(self.decision(self.up)[1]["budget"],150)
        self.s["last_exit"]={"BTC":1801}
        self.assertEqual(self.decision(self.up)[0],"hold")
        self.s["last_exit"]["BTC"]=1800
        self.assertEqual(self.decision(self.up)[0],"momentum")
        self.s["stop"]="daily"
        self.assertEqual(self.decision(self.up)[0],"hold")

    def test_no_fill_price_in_signal(self):
        for price in (98,102):
            data={a:dict(zip(range(60,1321,60),self.up+[price])) for a in sim.ASSETS}
            with patch.object(v3,"decide",wraps=v3.decide) as spy:
                results=v3.replay(data,[1320])
                self.assertEqual(spy.call_args.args[0],self.up)
                self.assertEqual(results["V3"]["fills"],2)

    def test_missing_minute(self):
        bars = {a:{i*60:100 for i in range(130)} for a in sim.ASSETS}
        del bars["ETH"][600]
        with self.assertRaises(ValueError):
            v3.compare(bars)

    def test_friction_isolation(self):
        prices={a:dict(zip(range(60,1321,60),self.dip+[99.5])) for a in sim.ASSETS}
        old = sim.FEE,sim.SLIP
        self.assertEqual(v3.replay(prices,[1320],2)["V3"]["fills"],0)
        self.assertEqual((sim.FEE,sim.SLIP),old)
        self.assertEqual(v3.replay(prices,[1320])["V3"]["fills"],2)

    def test_persistent_downtrend_and_cash_cap(self):
        falling = [100-i*.04 for i in range(19)]+[98.9,99.1]
        self.assertEqual(self.decision(falling)[0],"hold")
        self.s["cash"]=12
        self.assertLessEqual(self.decision(self.up)[1]["budget"],12)
        self.s["cash"]=0
        self.assertEqual(self.decision(self.up)[1]["budget"],0)
