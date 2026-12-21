# Multi-exchange market data prototype
Read-only research branch. No order submission or production deployment.
Build: g++ -std=c++23 -O2 -Wall -Wextra multi_feed/engine.cpp -o /tmp/qd-feed
Run: python3 multi_feed/bridge.py | /tmp/qd-feed
Coinbase public REST ticker and Alpaca IEX REST quotes are initial L1 adapters.
Alpaca requires existing environment credentials. No new subscriptions.
Output: venue symbol event_timestamp_ms bid ask mid spread_bps.
The C++ core rejects invalid, stale and non-increasing timestamps per venue/symbol.
Coinbase ticker timestamp refers to the last trade, not an independently timestamped quote.
This is polling, not a low-latency streaming engine. Future work: native WebSocket adapters,
sequence-aware L2 snapshots/deltas, bounded queues, reconnection and latency benchmarks.
Direct US equity exchange protocols require appropriate access and licensing.
No consolidated NBBO is calculated. No capital or trading state is modified.
