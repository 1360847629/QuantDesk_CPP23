import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import shadow399 as m
from shadow399 import D,H

T = 100*D


class ShadowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.db = m.open_study(self.path)
        self.addCleanup(self.db.close)

    def step(self,t,px=100,signal=None):
        return m.advance(self.db,t,{k:(px,px+.01,t) for k in m.ASSETS},signal)

    def state(self):
        return json.loads(self.db.execute("select data from observations order by hour desc limit 1").fetchone()[0])["state"]

    def test_signal(self):
        data = {k:{T-i*H:100 for i in range(721)} for k in m.ASSETS}
        data["BTC"][T] = 105
        self.assertEqual(m.choose(data,T),"BTC")
        data["BTC"][T]=99
        data["ETH"][T]=110
        self.assertIsNone(m.choose(data,T))

    def test_persist(self):
        self.step(T,signal="ETH")
        self.assertIsNone(self.state()["position"])
        self.step(T+H)
        saved=self.state()
        self.assertEqual(saved["position"]["asset"],"ETH")
        self.db.close()
        self.db=m.open_study(self.path)
        self.addCleanup(self.db.close)
        self.step(T+H+20,80)
        self.assertEqual(saved,self.state())
        self.step(T+2*H,80)
        self.assertEqual(self.state()["closed"],1)
        self.assertEqual(self.state()["loss"],-self.state()["net"])
        self.assertEqual([x.name for x in self.path.iterdir()],["shadow399.sqlite"])
        self.assertEqual((self.path/"shadow399.sqlite").stat().st_mode & 0o077,0)

    def test_expiry(self):
        self.step(T,signal="BTC")
        self.step(T+H)
        self.step(T+14*D+H,110)
        self.assertGreater(self.state()["net"],0)
        self.assertEqual(self.step(T+90*D),"complete")
        self.assertEqual(self.step(T+91*D),"complete")

    def test_skip_late(self):
        self.step(T,signal="ETH")
        self.step(T+H+301)
        self.assertIsNone(self.state()["position"])
        with self.assertRaises(ValueError):
            m.advance(self.db,T+2*H,{k:(1,1,T) for k in m.ASSETS})

    def test_stop(self):
        for i in range(5):
            self.step(T+i*D,signal="BTC")
            self.step(T+i*D+H)
            self.step(T+i*D+2*H,1)
        self.assertLessEqual(self.state()["loss"],2500)
        self.assertEqual(self.state()["closed"],3)

    @patch("shadow399.time.sleep")
    @patch("shadow399.public")
    def test_window(self,get,sleep):
        get.return_value=[[T-H,1,1,1,1,1],[T,2,2,2,2,1]]
        self.assertEqual(m.history(T)["BTC"],{T:1})
