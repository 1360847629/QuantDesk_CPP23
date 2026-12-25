import json
import unittest
from pathlib import Path
from replay394 import Bar
from replay399 import DAY,HOUR,Trail,forward,historical,january,regime,width


def bar(x):
    return Bar(x,x,x,x,1)


class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.t = 40*DAY
        self.bars = {self.t-i*HOUR:bar(100) for i in range(721)}

    def test_regime(self):
        self.assertFalse(regime(self.bars,self.t))
        self.bars[self.t] = bar(101)
        self.assertTrue(regime(self.bars,self.t))
        self.bars[self.t+HOUR] = bar(1)
        self.assertTrue(regime(self.bars,self.t))

    def test_width(self):
        self.assertEqual(width(self.bars,self.t),.04)
        self.bars[self.t+HOUR] = bar(1000)
        self.assertEqual(width(self.bars,self.t),.04)
        self.bars[self.t] = bar(200)
        self.assertEqual(width(self.bars,self.t),.12)

    def test_missing(self):
        self.assertFalse(regime({},self.t))
        self.assertIsNone(width({},self.t))

    def test_trailing(self):
        p = dict(entered=1,target=14*DAY+1,entry=100)
        policy = Trail({1:.05})
        self.assertFalse(policy.exit_due(p,2,110))
        self.assertTrue(policy.exit_due(p,3,104))
        self.assertTrue(policy.exit_due(p,p["target"],120))

    def test_forward_guard(self):
        data = (january(2027)-31*DAY,january(2028),{}, {})
        with self.assertRaises(ValueError):
            forward(data,january(2027))
        with self.assertRaises(ValueError):
            forward((0,1,{},{}),january(2028))
        with self.assertRaises(ValueError):
            historical((0,1),data)

    def test_frozen_baseline(self):
        def read(version):
            return json.loads(Path(__file__).with_name(f"V{version}_summary.json").read_text())
        old,new = read(398),read(399)
        for key in ("earlier","recent"):
            original = [r for r in old[key] if r["rule"]=="strength_14"]
            baseline = [{k:v for k,v in row.items() if k!="variant"}
                        for row in new[key] if row["variant"]=="baseline"]
            self.assertEqual(original,baseline)
