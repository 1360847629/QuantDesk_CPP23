import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import shadow399 as base
import shadow3911 as candidate

T = 100*base.D
WEEK = 7*base.D


class ConfirmationTests(unittest.TestCase):
    def setUp(self):
        self.data = {k:{T-i*base.H:100 for i in range(721)} for k in base.ASSETS}
        self.data["BTC"][T]=105

    def test_confirm(self):
        self.assertEqual(candidate.choose(self.data,T),"BTC")
        self.data["ETH"][T]=110
        self.assertEqual(candidate.choose(self.data,T),"ETH")

    def test_reject_reversal_or_tie(self):
        for prior in (106,105):
            self.data["BTC"][T-WEEK]=prior
            self.assertEqual(base.choose(self.data,T),"BTC")
            self.assertIsNone(candidate.choose(self.data,T))
        self.data["BTC"][T-WEEK]=100
        self.data["ETH"][T-WEEK]=90
        self.assertIsNone(candidate.choose(self.data,T))

    def test_missing(self):
        del self.data["BTC"][T-WEEK]
        with self.assertRaises(KeyError):
            candidate.choose(self.data,T)

    def test_independent_state(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            prices = {k:(100,100.01,T) for k in base.ASSETS}
            with closing(base.open_study(directory)) as a, closing(base.open_study(directory,"3911")) as b:
                base.advance(a,T,prices,"BTC")
                base.advance(b,T,prices,None)
                before = a.execute("SELECT data FROM observations").fetchone()
                self.assertNotEqual(before,b.execute("SELECT data FROM observations").fetchone())
                base.advance(b,T+base.H,{k:(100,100.01,T+base.H) for k in base.ASSETS})
                self.assertEqual(a.execute("SELECT data FROM observations").fetchall(),[before])
            self.assertEqual({f.name for f in directory.iterdir()},{"shadow399.sqlite","shadow3911.sqlite"})

    @patch("shadow3911.time.sleep")
    @patch("shadow399.run")
    def test_wiring(self,run,sleep):
        candidate.run("test")
        run.assert_called_once_with("test",version="3911",selector=candidate.choose)
