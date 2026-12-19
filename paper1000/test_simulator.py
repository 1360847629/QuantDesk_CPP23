import unittest
import tempfile
import simulator as m


class Tests(unittest.TestCase):
    def setUp(self):
        self.db = m.ledger(":memory:")

    def tick(self, t, price, action="hold"):
        m.step(self.db, t, dict.fromkeys(m.ASSETS, price), dict.fromkeys(m.ASSETS, action))
        return m.read(self.db)

    def test_signals(self):
        for price, name, exit_price in [(101,"momentum",99),(99,"reversion",101)]:
            self.assertEqual(m.signal([100]*20+[price], None), name)
            self.assertEqual(m.signal([100]*20+[exit_price], name), "sell")

    def test_limits_and_costs(self):
        s = self.tick(60,100,"momentum")
        self.assertAlmostEqual(s["cash"],600)
        self.assertLess(s["pnl"], -s["fees"])
        s = self.tick(120,220)
        self.assertTrue(all(p["qty"]*220 <= 300 for p in s["positions"].values()))
        s = self.tick(180,220,"sell")
        self.assertFalse(s["positions"])
        self.assertAlmostEqual(s["realized"],s["pnl"])
        self.assertLessEqual(self.db.execute("select max(quantity*price) from trades").fetchone()[0],200)
        self.assertEqual(m.RESERVE,99000)

    def test_daily(self):
        self.tick(60,100,"momentum")
        self.assertEqual(self.tick(120,94)["stop"],"daily")
        self.assertFalse(self.tick(180,100,"momentum")["positions"])
        self.assertTrue(self.tick(86400,100,"reversion")["positions"])

    def test_total(self):
        self.tick(60,100,"reversion")
        self.assertEqual(self.tick(120,80)["stop"],"cumulative")
        self.assertFalse(self.tick(86400,100,"momentum")["positions"])

    def test_restart(self):
        with tempfile.TemporaryDirectory() as d:
            self.db = m.ledger(d+"/db")
            s = self.tick(60,100,"momentum")
            self.db.close()
            self.db = m.ledger(d+"/db")
            self.assertEqual(self.tick(60,90,"sell"),s)
            self.assertEqual(self.db.execute("select count(*) from trades").fetchone()[0],2)

    def test_feed(self):
        data = {a:{t:100 for t in range(60,1380,60)} for a in m.ASSETS}
        data["BTC"][1260] = 101
        m.process(self.db,data,1500)
        self.assertEqual(m.read(self.db)["stamp"],0)
        m.process(self.db,data,1321)
        self.assertEqual(m.read(self.db)["fills"],1)
        self.assertAlmostEqual(self.db.execute("select price from trades").fetchone()[0],100.05)

    def test_advanced_fallback(self):
        from unittest.mock import patch
        def feed(url):
            if 'exchange.coinbase' in url:
                return [[60,1,1,1,1,1]]
            return {'candles':[dict(start=str(t), low='99', high='101', open='100',
                                    close=str(100 + (t//60)%2), volume='1') for t in range(0,1380,60)]}
        with patch.object(m.time,'time',return_value=1321), patch.object(m,'public_get',feed):
            self.assertEqual(m.poll(self.db)[:2], ('fresh','advanced'))
            self.assertEqual(m.read(self.db)['stamp'],1320)

    def test_failed_sources(self):
        from unittest.mock import patch
        with patch.object(m,'public_get',side_effect=[OSError(),{},[],[]]):
            self.assertIsNone(m.poll(self.db)[1])
            self.assertEqual(m.read(self.db)['stamp'],0)

    def test_frozen_window(self):
        from unittest.mock import patch
        rows = [[t,100,100,100,100,1] for t in range(0,1320,60)]
        with patch.object(m.time,'time',return_value=1321), patch.object(
                m,'public_get',side_effect=[rows,rows,{},rows,rows]):
            status, source, diagnostics = m.poll(self.db)
            self.assertIsNone(source)
            self.assertEqual(diagnostics['exchange']['flat'],['BTC','ETH'])
            self.assertFalse(m.traded_closes([[0,100,100,100,100,0]],60))
            self.assertEqual(m.read(self.db)['stamp'],0)
