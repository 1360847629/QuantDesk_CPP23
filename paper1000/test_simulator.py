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

    def test_ws_live_and_reconnect(self):
        from unittest.mock import patch
        stream = m.TradeStream()
        stream.reset('exchange', 1)
        for t in range(59,1440,60):
            for a in m.ASSETS:
                stream.accept(dict(product_id=a+'-USD', price=100+t/10000, size='1',
                    time=m.dt.datetime.fromtimestamp(t,m.dt.timezone.utc).isoformat()), t)
        with patch.object(m.time,'time',return_value=1385):
            self.assertEqual(m.poll(self.db,stream)[:2],('fresh','websocket'))
        self.assertEqual(m.read(self.db)['stamp'],1380)
        self.assertNotIn(60,stream.bars['BTC'])
        self.assertIsNone(stream.snapshot(1500)[1])
        stream.reset('advanced',1500)
        self.assertFalse(stream.bars['BTC'])
        self.assertIsNone(stream.snapshot(1501)[1])

    def test_socket_messages(self):
        from unittest.mock import Mock, patch
        for advanced in (False,True):
            stream = m.TradeStream()
            ws = Mock()
            trade = dict(type='match',product_id='BTC-USD',price='105',size='1',
                         time='1970-01-01T00:02:01Z')
            stream.accept(trade,200)
            self.assertFalse(stream.last)
            body = dict(channel='market_trades',events=[dict(trades=[trade])]) if advanced else trade
            ws.recv.side_effect = [m.json.dumps(body),TimeoutError()]
            with patch.object(m.time,'time',side_effect=[61,121]), self.assertRaises(TimeoutError):
                stream.session(ws,advanced)
            self.assertEqual(stream.bars['BTC'],{180:105})

    def test_socket_failover(self):
        from unittest.mock import patch
        stream = m.TradeStream()
        with patch('websockets.sync.client.connect',side_effect=[OSError('offline'),KeyboardInterrupt()]) as dial, patch.object(m.time,'sleep'), patch('builtins.print'):
            with self.assertRaises(KeyboardInterrupt):
                stream.run()
        self.assertIn('ws-feed.exchange',dial.call_args_list[0].args[0])
        self.assertIn('advanced-trade-ws',dial.call_args_list[1].args[0])
