import unittest
from stock_ledger import open_ledger, read, step, SYMBOLS
from stock_signals import decide

class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.db=open_ledger(":memory:",(960.25,980.50))
        self.q={a:(100.,100.1) for a in SYMBOLS}
    def tearDown(self):
        self.db.close()
    def test_shared_cash(self):
        initial=read(self.db)["cash"]
        self.assertAlmostEqual(initial,940.75)
        step(self.db,1,"session",self.q,{m+":"+a:"buy" for m in ("S1","S2") for a in SYMBOLS})
        s=read(self.db)
        self.assertAlmostEqual(s["cash"],initial-300)
        self.assertEqual(len(s["positions"]),12)
        self.assertTrue(all(p["cost"]<=25 for p in s["positions"].values()))
        step(self.db,1,"session",self.q,{"S1:AAPL":"sell"})
        self.assertEqual(read(self.db),s)
    def test_insufficient_cash(self):
        db=open_ledger(":memory:",(505.,505.))
        step(db,1,"session",self.q,{"S1:AAPL":"buy","S2:AAPL":"buy"})
        self.assertAlmostEqual(read(db)["cash"],0)
        self.assertEqual(len(read(db)["positions"]),1)
        db.close()
    def test_invalid_quote_rollback(self):
        before=read(self.db)
        with self.assertRaises(ValueError):
            step(self.db,1,"session",dict(self.q,AAPL=(101.,100.)),{"S1:AAPL":"buy"})
        self.assertEqual(read(self.db),before)
    def test_loss_stop(self):
        step(self.db,1,"session",self.q,{"S1:AAPL":"buy","S1:AMD":"buy"})
        q=dict(self.q,AAPL=(1.,1.1),AMD=(1.,1.1))
        step(self.db,2,"session",q,{"S1:NVDA":"buy"})
        s=read(self.db)
        self.assertTrue(s["models"]["S1"]["stop"])
        self.assertFalse(any(k.startswith("S1:") for k in s["positions"]))
    def test_signal_gap(self):
        bars=[(i*60,100+i*.1) for i in range(61)]
        self.assertEqual(decide(bars,"S1"),"buy")
        bars[-1]=(99999,110)
        self.assertEqual(decide(bars,"S1"),"hold")

if __name__=="__main__":
    unittest.main()
