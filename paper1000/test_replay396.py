import json
import unittest
from pathlib import Path
from replay394 import Bar
from replay396 import rebound, metrics, DAY, evaluate


class StudyTests(unittest.TestCase):
    def test_threshold(self):
        prior = Bar(96,95,97,96,1)
        event = Bar(100,88,101,97,2)
        self.assertTrue(rebound(event,prior))
        self.assertFalse(rebound(event._replace(close=96.99),prior))
        self.assertFalse(rebound(event,prior._replace(close=97.1)))

    def test_daily(self):
        self.assertIsNone(metrics(0,DAY*3,{}))
        self.assertGreater(metrics(0,3*DAY,{0:100100}),0)
        self.assertIsNone(metrics(1,3*DAY,{0:100100}))

    def test_overlap(self):
        with self.assertRaises(ValueError):
            evaluate((0,10),(9,20))

    def test_baselines(self):
        def read(v):
            return json.loads(Path(__file__).with_name(f"V{v}_summary.json").read_text())
        old,new = read(395),read(396)
        for a,b in (("2023_to_2025","earlier"),("recent_year","recent")):
            for ref in old[a]:
                matches = [row for row in new[b] if all(row[k]==ref[k]
                           for k in ("rule","delay","spread"))]
                self.assertEqual(len(matches),1)
                for key in ("net","closed","drawdown","fees","without_best"):
                    self.assertEqual(matches[0][key],ref[key])
