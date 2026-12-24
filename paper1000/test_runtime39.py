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
        self.t = int(time.time())//60*60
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
            r.replay(k,{self.t+i*60:100+i%11 for i in range(100)})

    def test_missing(self):
        with self.assertRaises(ValueError):
            r.connect(self.path/"missing")
