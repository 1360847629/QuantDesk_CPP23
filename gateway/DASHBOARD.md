# QuantDesk private paper account

In the codespaces/paper-readonly Codespace run from the repository root

```sh
git pull --ff-only
python3 -I gateway/dashboard.py
```

Open Ports, verify 8765 is Private, then open its forwarded URL in a new browser tab. Keep it private. This single-user viewer relies on GitHub's port authentication and a trusted workspace. At startup set a unique password of at least 16 characters at the hidden prompt, or configure QD_OWNER_PASSWORD as a personal Codespaces secret. Never use a broker key as the password. Sign in on the private forwarded page. Sessions expire after 15 minutes or when you sign out or restart. Use a trusted, dedicated browser profile. Keep port 8765 private. It reads QD_PAPER_KEY_ID and QD_PAPER_SECRET_KEY from Codespaces secrets. Never share those values. Connections use the Alpaca paper hostname only.

The page reloads every 60 seconds while open. Times are UTC. Equity change compares current equity with last_equity. Open P&L sums unrealized_pl. Orders show at most 50 latest records. Requests are sequential and may reflect slightly different times. A failed refresh removes the snapshot. Use Ctrl+C to stop the server and stop the Codespace when finished. No trading workers are started.

## Private research and order review

Market watch polls the latest IEX bid and ask for 12 US instruments every ten seconds while that view is open. These are single-venue snapshots. The server labels crossed, missing or older-than-30-second quotes. IEX availability depends on the account. No synthetic price is substituted on a feed failure.

Risk & signals refreshes once per minute. It uses the latest common completed session, compares close to 20 sessions ago, and standardizes price or the SPY/QQQ log ratio against the preceding 20 observations. A move below minus one standard deviation triggers the reversal rule. A spread beyond one standard deviation favors the relatively weaker leg. These descriptive rules have no automatic order connection. Portfolio statistics use available daily equity observations over one year, skipping missing and leading zero observations. They do not correct for deposits or withdrawals.

Order preview checks proposed whole-share DAY limits for SPY, QQQ, AAPL, MSFT or TLT. For edits, supply the broker order UUID from Alpaca. Only unfilled limits are replaceable. A working order for the same instrument blocks another ticket. A price change can affect broker priority.

The preview includes remaining buy limit commitments in cash and gross exposure checks. The $100 stop measures equity decline from the previous close. It blocks new purchases while breached. Sales require sufficient inventory. Cancellations remain available without a quote. The checks do not liquidate, cancel existing orders automatically, latch intraday losses, cover concurrent broker activity, guarantee the cash floor after fees, or prevent losses from market movement. The earlier standalone gateway service has separate controls and is not started by the dashboard.

The private HTTP server can preview tickets only. The disconnected Python adapter defaults to disabled and is tested with injected mock transports. There is no credentialed order test, automatic execution or background scheduler. Do not connect the adapter to unattended strategies. Before any future submission, reconcile pending orders and account state, serialize approvals, and retain broker IDs to resolve ambiguous responses.

The optional public Monitoring tab reads public benchmark snapshots and measures manual API health requests from the browser. Sample success is local to that tab and does not estimate historical uptime. It does not request private account data or contact Grafana or Prometheus.

## Private Nasdaq depth

Market watch polls 12 IEX symbols. Trading permissions are unchanged. The separate depth panel reads only ~/.quantdesk/nasdaq-depth.json on the server. Use a private directory and owner-only file permissions. An authorized local snapshot uses state "file", symbol (one watchlist ticker), ts (Unix seconds), bids (descending) and asks (ascending). Each level is a pair of decimal USD price and positive integer share count. File mode never claims live delivery.

Optional live access requires your own permitted Nasdaq TotalView entitlement and Databento access. Confirm charges before choosing to activate it. Keep DATABENTO_API_KEY in the private environment. With the official databento Python package installed in a virtual environment, run python3 gateway/nasdaq_depth.py --live AAPL from the repository root. Start one collector only. It replaces the snapshot file. The viewer refreshes every ten seconds. It hides stream data older than 15 seconds. Restart the collector after disconnect for a fresh snapshot. No redistribution or broker orders.

## IEX WebSocket mode

Use one private instance. Stop any other IEX subscriber on this account first. From the repository root on Linux:

```sh
python3 -m venv ~/.quantdesk-iex
~/.quantdesk-iex/bin/python -m pip install websockets==15.0.1
g++ -std=c++23 -O3 -Wall -Wextra -Werror -pthread -fPIC -shared gateway/quote_engine.cpp -o gateway/quote_engine.so
~/.quantdesk-iex/bin/python -B -m unittest discover -s gateway -p test_iex_feed.py
~/.quantdesk-iex/bin/python -I -B gateway/dashboard.py --stream
```

Open Live IEX on private port 8765. The socket receives trades and quotes continuously and the display refreshes every two seconds. Without --stream this page uses REST. One connection per dashboard, in-memory prices, no execution. A disconnect clears the current book and retries with backoff. No missed-event backfill. Session counts include symbols seen even if stale. The C++23 library computes microprice, spread and imbalance using the latest valid top of book and reports nearest-rank receipt ages over up to 4,096 quotes. These times include clock offset and are not matching engine timings.

## Custom IEX watchlist and native benchmark

In Live IEX choose Search stocks & edit watchlist. Search the active US equity directory, select a ticker, and click Add ticker. Remove with × or restore the original list. Only the shared stream changes. The 1–30 ticker selection persists in ~/.quantdesk/watchlist.json. Changing it clears old prices and statistics and updates subscriptions on the same socket. There is no backfill during changes. A listed ticker may have no IEX activity.

The feed thread submits validated quotes to a bounded single-producer single-consumer queue with lock-free atomic indices. A C++ worker calculates metrics. It parks while idle. A full queue applies backpressure. Snapshot reads drain the queue under the producer lock. Python handles network traffic and trades. The complete pipeline is not lock-free.

Run from the repository root

```sh
g++ -std=c++23 -pthread -O3 gateway/quote_bench.cpp -o /tmp/qd-bench && /tmp/qd-bench
```

This checks 500,000 synthetic updates across 30 slots after warmup. Throughput covers the full run. Percentiles cover only the final 4,096 updates from enqueue attempt through computation, including scheduling and queue delays. They exclude network, parsing and display time.

## Private recording, replay and profiling

Stop the existing stream before starting another. With the shared library built as above, use the following commands from the repository root.

```sh
~/.quantdesk-iex/bin/python -I -B gateway/dashboard.py --stream --record
# Ctrl+C finalizes the file. Substitute the printed path below.
~/.quantdesk-iex/bin/python -I -B gateway/tape.py ~/.quantdesk/recordings/iex-EXAMPLE.jsonl --speed 10
g++ -std=c++23 -pthread -O3 -DQD_PROFILE gateway/quote_bench.cpp -o /tmp/qd-profile && /tmp/qd-profile
```

Recording is opt-in. Each launch creates a new owner-only file outside the repository. Keep recordings private and remove old files when finished. Each file stops at 32 MiB or queue saturation. Capture uses a background writer and stores selected quote/trade fields, receipt times, watchlist resets and a SHA-256 footer. This is application event capture, not raw network packets. Stop with Ctrl+C before replay. A forced exit can leave an incomplete file. Integrity is checked at the end before printing results.

Replay runs offline in its own process. Use speed 0 for maximum throughput or 1 for original arrival timing. Watchlist changes and reconnects reset the displayed book. The report shows total captured event count and the final segment's metrics and trades. No orders or broker connection are involved.

The optional profile reports mean enqueue-attempt to worker delay, mean worker calculation and timing overhead, and full-queue retry count over the measured synthetic run. Retries are repeated attempts, not dropped quotes. Instrumentation affects timings. Run the regular benchmark separately for throughput.

## Native WebSocket and offline packet lab

Build from the repository root with a current libcurl supporting ws and wss, its development headers and C++23. Use only one dashboard process. In the private Codespace run

```sh
g++ -std=c++23 -O3 -fPIC -shared gateway/ws_client.cpp $(pkg-config --cflags --libs libcurl) -o gateway/ws_client.so
g++ -std=c++23 -O3 -pthread -fPIC -shared gateway/quote_engine.cpp -o gateway/quote_engine.so
~/.quantdesk-iex/bin/python -B -m unittest discover -s gateway -p 'test_native.py'
~/.quantdesk-iex/bin/python -B -m unittest discover -s gateway -p 'test_packets.py'
~/.quantdesk-iex/bin/python -I -B gateway/dashboard.py --stream --native --record
```

The optional C++ transport handles TLS WebSocket I/O with libcurl. Python handles subscription state, JSON decoding, event checks and reconnects. Without --native the original Python transport remains available. Stop capture cleanly before replay. Replace the example filename and use a fresh output file each time.

```sh
cd ~/.quantdesk/recordings
lab=/workspaces/QuantDesk_CPP23/gateway/packet_lab.py
~/.quantdesk-iex/bin/python -I -B "$lab" iex-EXAMPLE.jsonl --capture demo.pcap --symbol AAPL --side buy --qty 150 --limit 100
~/.quantdesk-iex/bin/python -I -B "$lab" demo.pcap --symbol AAPL --side buy --qty 150 --limit 100
```

Offline only. Each recorded event or reset becomes one UDP datagram between connected localhost sockets. The receiver records actual datagram payloads and receive timestamps in classic PCAP USER0 (147). No Ethernet, IP, UDP header or exchange wire capture. Only load your own trusted files. The reader checks lengths and replays in order at maximum speed. For recorded timing use tape.py. Keep all files private.

One hypothetical immediate-or-cancel limit order is active at replay start. It uses the first valid quote for the symbol, matches only against the opposite displayed price if marketable, caps size at displayed lots times an assumed 100 shares per lot, and cancels the remainder. No queues, subsequent fills, fees, venue routing or trading API. Confirm the source size convention before interpreting results.

Local quote latency covers UDP send through receive, decode, validation, C++ handoff and analytics readback, including the simulated decision for its one quote. File I/O, provider network time and broker execution are excluded. The separate decision_us measures that single decision from local send. Compare unpinned runs with --cpu N (an allowed Linux CPU) to assess worker affinity. Pinning is opt-in and can worsen performance on shared CPUs.

## Independent US depth collectors

Market watch displays all supplied price levels and cumulative shares per venue, independently of the IEX list. Run the following inside the private Codespace from the project root. The check prints configuration flags only. It cannot establish entitlements.

```sh
~/.quantdesk-iex/bin/python -I -B gateway/nasdaq_depth.py --check
```

For a permitted feed, install the official databento SDK in that environment and store DATABENTO_API_KEY in Codespaces secrets. Explicitly verify the dataset and any fees before starting a live subscription. Example for an entitled Nasdaq account

```sh
~/.quantdesk-iex/bin/python -I -B gateway/nasdaq_depth.py --live AAPL --dataset XNAS.ITCH
```

Use one process per licensed venue and one symbol per process. Additional choices are XNYS.PILLAR and ARCX.PILLAR. Each requires its own access. These are separate books. No consolidated national order book is implied. A disconnected or stale stream is hidden. Use only trusted files and keep the port private.


## Moomoo depth viewer for Windows

This standalone viewer runs on the same PC as [Moomoo OpenD](https://openapi.moomoo.com/moomoo-api-doc/en/opend/opend-intro.html). It needs no Databento key or Alpaca credentials. Use an existing account with US order book API permission. Check the entitlement and price before proceeding. App access may differ from API access. Keep OpenD on localhost, sign in directly there and leave it running. Do not enable trading or expose ports.

From the repository root on the codespaces/paper-readonly branch with Windows Python 3.11 including Tk, run in PowerShell

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install moomoo-api tzdata
.\.venv\Scripts\python.exe gateway\moomoo_depth.py AAPL
```

Replace AAPL with another supported ticker. This requests one order book through the local quote service on port 11111. It polls every two seconds and shows up to ten levels per side. Cumulative totals start at the best quote. Imbalance equals bid shares minus ask shares divided by their combined total, using the visible rows.

The viewer interprets unzoned US exchange timestamps as Eastern time. It hides missing, crossed, invalid or one-level books and hides quotes when either side is older than 15 seconds. Quiet markets may therefore show no depth. Check permissions and your system clock during active trading. No simulated fallback, trading actions, uploads or public data redistribution. Close the window to stop.

## Browser depth with Moomoo

Keep port 8766 private. Use the Python environment with websockets 15 or 16 and run from the project root.

```sh
g++ -std=c++23 -O3 -fPIC -shared -pthread gateway/quote_engine.cpp -o gateway/quote_engine.so
python3 -I gateway/moomoo_web.py
```

Select Connect Moomoo and allow only quote:read. Check the source label. WebSocket means a named venue sent a usable push. REST snapshots are the fallback when pushes are missing, stale or lack venue identity. Updates are processed on receipt and the browser requests the latest rendered view every 400 ms. A change in source resets best-level order flow imbalance (OFI). A missing first value is intentional. OFI compares consecutive received best-price queues, so it cannot recover missed messages or individual order activity. The displayed imbalance covers all returned levels.

Queue timings run from Python submission through receipt of the native result, using a rolling window of up to 1,024 updates. The 500-event volatile replay stores venue views, including snapshot fallback, in receipt order for one ticker. It is private to this single-user process. Select Live to resume. Changing ticker or disconnecting clears access to the previous buffer. Closing the browser stops the upstream subscription after inactivity. Restarting requires new authorization.
