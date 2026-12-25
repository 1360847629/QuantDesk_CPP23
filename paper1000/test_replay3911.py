import unittest
import json
from pathlib import Path
from replay394 import Bar
from replay3911 import DAY, confirms, paired, daily, study


class ConfirmationTests(unittest.TestCase):
    def setUp(self):
        price = lambda x: Bar(x,x,x,x,1)
        self.data = {k:{0:price(100),7*DAY:price(v),8*DAY:price(1)}
                     for k,v in (("BTC",103),("ETH",105))}

    def test_leader(self):
        self.assertTrue(confirms(self.data,7*DAY,"ETH"))
        self.assertFalse(confirms(self.data,7*DAY,"BTC"))
        del self.data["BTC"][0]
        self.assertFalse(confirms(self.data,7*DAY,"ETH"))

    def test_no_future_or_tie(self):
        self.assertFalse(confirms(self.data,8*DAY,"ETH"))
        self.data["BTC"][7*DAY]=self.data["ETH"][7*DAY]
        self.assertFalse(confirms(self.data,7*DAY,"BTC"))

    def test_paired(self):
        self.assertEqual(paired([1]*40,[0]*40),[40,40])
        self.assertEqual(paired(list(range(40)),list(range(40))),[0,0])
        with self.assertRaises(ValueError):
            paired([1],[1,2])

    def test_daily(self):
        self.assertEqual(list(daily(1,3*DAY,{0:100030,2:99990})),[30,0,-40])

    def test_overlap(self):
        with self.assertRaises(ValueError):
            study((0,3),(2,5))

    def test_reference(self):
        def read(v):
            return json.loads(Path(__file__).with_name(f"V{v}_summary.json").read_text())
        old,new=read(399),read(3911)
        for period in ("earlier","recent"):
            refs=[r for r in old[period] if r["variant"]=="regime"]
            for ref,row in zip(refs,new[period],strict=True):
                ref.pop("variant")
                self.assertEqual(ref,row["benchmark"])
