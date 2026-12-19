"""Read-only Coinbase Exchange monitor. One connection per API process."""
import asyncio
import json
import math
import time
from datetime import datetime

from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException

URL = "wss://ws-feed.exchange.coinbase.com"
PAIRS = ("BTC-USD", "ETH-USD")
SUBSCRIBE = json.dumps({"type": "subscribe", "product_ids": PAIRS,
                        "channels": ["ticker_batch"]})


class Monitor:
    def __init__(self):
        self.latest = {}
        self.started = time.monotonic()
        self.connected = False
        self.failures = self.events = 0

    def ingest(self, frame):
        msg = json.loads(frame)
        if not isinstance(msg, dict) or msg.get("type") == "error":
            raise ValueError("Unexpected feed reply")
        pair = msg.get("product_id")
        if msg.get("type") not in ("ticker", "ticker_batch") or pair not in PAIRS:
            return
        price = float(msg["price"])
        if not math.isfinite(price) or price <= 0:
            raise ValueError("Invalid price")
        stamp = msg.get("time")
        event = None
        if stamp:
            parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                return
            event = parsed.timestamp()
            previous = self.latest.get(pair)
            if event > time.time()+2 or (previous and previous[1] is not None and event <= previous[1]):
                return
        self.latest[pair] = (price, event, time.monotonic())
        self.events += 1

    def status(self):
        now = time.monotonic()
        products = {}
        for pair in PAIRS:
            sample = self.latest.get(pair)
            if not sample:
                products[pair] = {"status": "waiting"}
                continue
            price, event, received = sample
            age = now - received
            event_age = time.time()-event if event is not None else None
            state = "stale"
            if self.connected and age <= 30:
                if event_age is None:
                    state = "timestamp unavailable"
                elif -2 <= event_age <= 30:
                    state = "fresh"
            products[pair] = dict(status=state, last_price_usd=price,
                                  received_seconds_ago=round(age, 2),
                                  exchange_time_unix=event)
        return dict(source="Coinbase Exchange ticker_batch", connected=self.connected,
                    uptime_seconds=int(now-self.started), events=self.events,
                    failures=self.failures, products=products)

    async def run(self):
        delay = 1
        while True:
            try:
                async with connect(URL, open_timeout=8, close_timeout=2,
                                   max_queue=8, max_size=65536, compression=None) as ws:
                    await ws.send(SUBSCRIBE)
                    self.connected = True
                    start = time.monotonic()
                    while True:
                        self.ingest(await asyncio.wait_for(ws.recv(), timeout=60))
                        if time.monotonic()-start > 60:
                            delay = 1
            except (OSError, WebSocketException, ValueError, KeyError, TypeError,
                    AttributeError, OverflowError):
                self.failures += 1
            finally:
                self.connected = False
            await asyncio.sleep(delay)
            delay = min(300, delay*2)
