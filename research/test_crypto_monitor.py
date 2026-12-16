import asyncio
import json
import time
import unittest
from unittest.mock import patch
from websockets.asyncio.server import serve
import crypto_monitor as feed


class TestMonitor(unittest.IsolatedAsyncioTestCase):
    def test_freshness(self):
        m = feed.Monitor()
        m.connected = True
        def update(price, stamp=None):
            m.ingest(json.dumps(dict(type="ticker", product_id="BTC-USD",
                                     price=price, time=stamp)))
        def btc():
            return m.status()["products"]["BTC-USD"]
        update("5")
        self.assertEqual(btc()["status"], "timestamp unavailable")
        with self.assertRaises(ValueError):
            update("NaN")
        update("6", "2020-01-01T00:00:00Z")
        update("7", "2019-01-01T00:00:00Z")
        self.assertEqual(btc()["last_price_usd"], 6)
        self.assertEqual(btc()["status"], "stale")
        self.assertEqual(m.status()["products"]["ETH-USD"]["status"], "waiting")

    async def test_reconnect(self):
        requests = []
        async def handler(ws):
            requests.append(json.loads(await ws.recv()))
            if len(requests) == 1:
                return
            for pair in feed.PAIRS:
                await ws.send(json.dumps(dict(type="ticker", product_id=pair,
                    price="100", time=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))))
            await ws.wait_closed()

        async with serve(handler, "127.0.0.1", 0) as srv:
            port = srv.sockets[0].getsockname()[1]
            with patch.object(feed, "URL", f"ws://127.0.0.1:{port}"):
                m = feed.Monitor()
                task = asyncio.create_task(m.run())
                try:
                    async with asyncio.timeout(6):
                        while m.events < 2:
                            await asyncio.sleep(.05)
                    self.assertEqual(m.failures, 1)
                    self.assertTrue(all(p["status"] == "fresh" for p in m.status()["products"].values()))
                    self.assertEqual(requests, [dict(type="subscribe", product_ids=list(feed.PAIRS),
                                                   channels=["ticker_batch"])]*2)
                finally:
                    task.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await task
                self.assertFalse(m.connected)
