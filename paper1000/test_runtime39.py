import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
import runtime39 as r

class TestWorker(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.t = 1770000300 // 900 * 900
        clock = patch("time.time",return_value=self.t+15)
        clock.start()
        self.addCleanup(clock.stop)
        for i,name in enumerate(("paper1000.sqlite","paper-v2.sqlite")):
            db = r.simulator.ledger(self.path/name)
            db.execute("CREATE TABLE comparison(start INTEGER)")
            db.execute("INSERT INTO comparison VALUES(0)")
            db.commit()
            for j,action in enumerate(("momentum","sell")):
                r.simulator.step(db,self.t-600+i*120+j*60,{"BTC":100,"ETH":100},
                                 {"BTC":action,"ETH":"hold"},order_limit=10)
            db.close()
        self.db = r.connect(self.path)
        self.addCleanup(self.db.close)
        self.frames = {a:([100+i*.1 for i in range(60)]+[107],107,107) for a in ("BTC","AAPL")}
        self.frames["BTC"] = ([100]*120+[103]*45+[101.5]*15+[102.1],102.1,102.1)

    def state(self):
        return json.loads(self.db.execute("SELECT data FROM v39").fetchone()[0])

    def test_restart(self):
        start = self.state()
        self.assertLess(start["cash"],100000)
        self.assertGreater(start["losses"]["momentum"],0)
        r.commit(self.db,self.t,self.frames)
        s = self.state()
        self.assertEqual(s["fills"],2)
        self.assertEqual(s["cash"],start["cash"]-sum(p["basis"] for p in s["positions"].values()))
        db = r.connect(self.path)
        r.commit(db,self.t,self.frames)
        db.close()
        self.assertEqual(s,self.state())

    def test_rollback(self):
        before = self.state()
        self.db.execute("CREATE TRIGGER fail BEFORE UPDATE ON v39 BEGIN SELECT RAISE(ABORT,'test'); END")
        with self.assertRaises(r.sqlite3.Error):
            r.commit(self.db,self.t,self.frames)
        self.assertEqual(before,self.state())
        self.assertEqual(self.db.execute("SELECT count(*) FROM v39_events").fetchone()[0],0)

    def test_stops(self):
        for key,value in (("losses",dict(momentum=2500,mean_reversion=0)),("baseline",102000)):
            s = self.state()
            s[key] = value
            r.tick(s,self.t,self.frames,lambda *args: self.fail())

    def test_sell_and_replay(self):
        r.commit(self.db,self.t,self.frames)
        with patch("time.time",return_value=self.t+62):
            r.commit(self.db,self.t+60,{k:([],100,100) for k in self.frames})
        self.assertFalse(self.state()["positions"])
        self.assertEqual(self.state()["fills"],4)
        r.connect(self.path).close()
        for k in self.frames:
            r.replay(k,{self.t+i*60:100+i%11 for i in range(240)})

    def test_missing(self):
        with self.assertRaises(ValueError):
            r.connect(self.path/"missing")

    def test_crypto_recovery(self):
        bars = [100]*165+[97]*15+[97.6]
        self.assertEqual(r.crypto391.entry(bars,self.t,97.6,97.6,997),None)
        bars = [100]*120+[101]*45+[97]*15+[97.6]
        key,target = r.crypto391.entry(bars,self.t,97.6,97.6,997)
        self.assertEqual(key,"mean_reversion")
        self.assertGreater(target,97.6)

    def test_crypto_filters(self):
        bars,bid,ask=self.frames["BTC"]
        for sample,t,price,budget in ((bars,self.t+60,ask,997),(bars,self.t,ask+.2,997),
                                      (bars[:-1],self.t,ask,997),(bars,self.t,ask,100)):
            self.assertIsNone(r.crypto391.entry(sample,t,bid,price,budget))

    def test_trailing_stop(self):
        p=dict(entry=100,entered=self.t)
        self.assertFalse(r.crypto391.exit_due(p,self.t+60,101.6))
        self.assertTrue(r.crypto391.exit_due(p,self.t+120,100.9))
