import datetime as dt
import unittest
from unittest.mock import patch

import monthly_s4 as m


class MonthlyTests(unittest.TestCase):
    def setUp(self):
        self.today = dt.date(2026,12,26)
        self.bars = {k:[dict(t=str(self.today-dt.timedelta(days=i))+"T05:00:00Z",
                             v=100,c=100.) for i in range(220,0,-1)] for k in m.UNIVERSE}

    def fetch(self, token=None):
        with patch.object(m,"get",return_value=dict(bars=self.bars,next_page_token=token)):
            return m.history(self.today)

    def test_signal(self):
        dates,h = self.fetch()
        self.assertEqual(dates[-1],self.today-dt.timedelta(days=1))
        self.assertIsNone(m.select(h,"AAPL"))
        h["AAPL"][-1] = 105
        self.assertEqual(m.select(h),"AAPL")
        h["SPY"][-1] = 105
        self.assertIsNone(m.select(h,"AAPL"))

    def test_missing_or_invalid(self):
        with self.assertRaises(ValueError):
            self.fetch("more")
        self.bars["AAPL"][-1]["c"] = float("nan")
        with self.assertRaises(ValueError):
            self.fetch()
        self.bars["AAPL"].pop()
        with self.assertRaises(ValueError):
            self.fetch()

    def test_stale(self):
        for rows in self.bars.values():
            del rows[-5:]
        with self.assertRaises(ValueError):
            self.fetch()

    def test_band(self):
        _,h = self.fetch()
        for name in ("NVDA","AMD"):
            h[name][-30] = 120
        h["NVDA"][-1] = 110
        h["AMD"][-1] = 109.5
        self.assertEqual(m.select(h),"NVDA")
        self.assertEqual(m.select(h,"AMD"),"AMD")
        h["AMD"][:100] = [150]*100
        self.assertEqual(m.select(h,"AMD"),"NVDA")

    def test_forward_only_and_restart(self):
        import sqlite3
        import tempfile
        from contextlib import closing
        _,h = self.fetch()
        h["AMD"][-1] = 110
        dates = [dt.date(2026,12,31),dt.date(2027,1,4)]
        with tempfile.TemporaryDirectory() as tmp:
            with closing(sqlite3.connect(tmp+"/test.db")) as db:
                m.observe(db,dt.datetime(2027,1,1,tzinfo=m.NY),dates[:1],h)
            with closing(sqlite3.connect(tmp+"/test.db")) as db:
                for _ in range(2):
                    m.observe(db,dt.datetime(2027,1,5,tzinfo=m.NY),dates,h)
                self.assertEqual(db.execute("SELECT * FROM monthly").fetchall(),
                                 [("2027-01","2026-12-31","AMD")])
                db.execute("DELETE FROM monthly")
                db.execute("UPDATE preview SET observed=2000000000")
                m.observe(db,dt.datetime(2027,1,5,tzinfo=m.NY),dates,h)
                self.assertFalse(db.execute("SELECT * FROM monthly").fetchall())
