import json
import unittest
from pathlib import Path
from replay394 import Bar
from replay3910 import DAY,HOUR,band,returns,schedule,forward,historical,january


class CadenceTests(unittest.TestCase):
    def test_band(self):
        self.assertIsNone(band([0]*365))
        xs = [.01,-.01,0]*100
        self.assertEqual(band(xs),band(xs))
        lo,hi=band(xs)
        self.assertLess(lo,0)
        self.assertGreater(hi,0)

    def test_idle_days(self):
        xs=list(returns(0,3*DAY,{0:101000,2:100000}))
        self.assertEqual(len(xs),3)
        self.assertEqual(xs[1],0)
        self.assertAlmostEqual(xs[2],100/101-1)

    def test_schedule(self):
        t=31*DAY
        hours={k:{i:Bar(100,100,100,100,1) for i in range(0,t+DAY,HOUR)}
               for k in ("BTC","ETH")}
        hours["BTC"][t+6*HOUR]=Bar(110,110,110,110,1)
        data=(0,t+DAY,None,hours)
        self.assertEqual(schedule(data),[(t+6*HOUR,{"strength":"BTC"})])
        hours["BTC"][t+7*HOUR]=Bar(1,1,1,1,1)
        self.assertEqual(schedule(data),[(t+6*HOUR,{"strength":"BTC"})])

    def test_future_guard(self):
        with self.assertRaises(ValueError):
            forward((january(2027)-31*DAY,january(2028),{},{}),january(2027))
        with self.assertRaises(ValueError):
            historical((0,1),(1,january(2028)))

    def test_benchmark(self):
        def read(v):
            return json.loads(Path(__file__).with_name(f"V{v}_summary.json").read_text())
        old,new=read(399),read(3910)
        for period in ("earlier","recent"):
            refs=[r for r in old[period] if r["variant"]=="regime"]
            rows=[r for r in new[period] if r["cadence_hours"]==24 and r["hold_days"]==14]
            self.assertEqual(len(rows),len(refs))
            for ref,row in zip(refs,rows):
                for k in ref.keys()-{"variant"}:
                    self.assertEqual(ref[k],row[k])
