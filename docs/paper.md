# Trading, research and local operations

## Review the browser build

Download the **quantdesk-interactive-preview** artifact from a passing Browser analytics verification run. Unzip it outside your repository, enter the directory containing desk.html and run

```sh
python -m http.server 8044 --bind 127.0.0.1
```

Open http://127.0.0.1:8044/desk.html#Trading or http://127.0.0.1:8044/desk.html#Experiments in a modern browser. Use localhost or HTTPS for crypto.randomUUID. The source web directory alone lacks generated feeds and compiled modules.

### Execution model

The two paper accounts each start with USD 100,000. Select Snapshot replay for a dated Coinbase book or Live feed for BTC-USD and ETH-USD websocket depth. The two modes never share balances. The live chart aggregates sampled midpoints in UTC minutes. The lower bars count quote samples. Overview has historical equity and ETF candles with share volume.

Market orders take displayed liquidity across up to 20 levels and expire any remainder. Limits cross at resting prices and wait for future marketable quotes. Same-side resting orders are prioritized by price then insertion order. Edit replaces the remaining size and loses priority. Try a small resting buy at USD 1, edit, then cancel. Halt cancels all resting orders. A USD 2,000 equity loss from the first daily UTC observation locks resumption until the next observed UTC day and manual resume.

The browser engine uses millionths of a coin, USD cents and 10 bp costs with conservative cent rounding per execution. It reserves buy cash and sell inventory, rejects accepted IDs and matching open tickets, and caps each asset at USD 50,000 at order entry. Market moves can push existing exposures over the cap. Weighted average basis includes buy fees. Realized profit deducts allocated basis from net sale proceeds. Gross and net agree because shorting and leverage are disabled. Crypto is the only sector in this account. One-day historical VaR uses the smallest loss in the worst rounded-up 5% of aligned BTC and ETH daily observations. CVaR averages that tail. Both use current marked exposures. Stress shocks are hypothetical.

The browser simulates taking quotes without exchange priority, latency, market impact or a broker. Updates are sampled at most every 300 ms per pair. Reconnects and new replay snapshots reset visible liquidity. Feed loss disables entry after disconnect or a five-second silence. Last marks can be stale. The journal survives normal reloads on this browser and origin. Keep one trading tab open. There is no durable server execution, background processing guarantee, signed audit log or cross-device reconciliation. Export before clearing browser data. Never put a personal journal in public web assets.

## Research and SQL

The Pages and PR builds regenerate market.duckdb and experiments.json. Bars include up to 756 sessions per ticker. Adjusted data use up to 2,500 common sessions across SPY, QQQ, AAPL, MSFT and TLT. Source duplicate session dates fail the build. The missing count compares each candle series to observed peer dates after its first bar. It cannot identify a holiday or outage missing from every series. Primary keys enforce uniqueness and support lookup.

Each trial computes trends, daily volatility, lagged returns and a log spread from observed closes. Signals formed on day t enter at t+1 close and earn the following close-to-close return. Training uses the first 55% with two boundary rows removed. Validation runs up to 75% with the same gap. The last 25% is held out. The 10, 21 and 63 session windows compete on validation cumulative return only. The ridge model uses training normalization and a unit L2 penalty to predict SPY direction. Relative value takes opposite half weights beyond one trailing standard deviation. The factor model holds the highest trend divided by volatility. Reversal and trend allocate equal slots to eligible negative and positive moves respectively. Cash earns zero. Costs use 10 bp per unit of target weight change including open and close. No borrow, drift adjustment or capacity model is applied here. The fixed universe and repeated inspection of holdout results can bias research. Archive snapshots to retain earlier builds.

```sql
SELECT symbol, stddev_samp(ret)*sqrt(252) AS annual_vol
FROM returns_daily GROUP BY symbol;
SELECT * FROM experiments WHERE selected ORDER BY validation DESC;
EXPLAIN SELECT * FROM bars WHERE symbol='SPY' AND day=DATE '2025-01-03';
```

## Local service on Linux or WSL

From the checkout with Docker Compose v2, Python 3.12 and OpenSSL installed, run the following. Set PREVIEW to the unzipped artifact directory. Keep private files outside shared or synchronized folders.

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install duckdb==1.4.3 numpy
python scripts/test_warehouse.py
node scripts/test_oms.js
mkdir -p ops/feeds
cp "$PREVIEW/feeds/market.duckdb" ops/feeds/
# Optional, while the SQL container is stopped
python scripts/warehouse.py ops/feeds/private.duckdb "$HOME/Downloads/journal.json"
export QD_PASSWORD="$(openssl rand -hex 24)"
docker compose -f ops/compose.yaml up -d --build
curl -f http://127.0.0.1:8050/health
docker compose -f ops/compose.yaml logs --tail=40 sql
```

The non-root container needs read access to mounted database files. Check bind-mount permissions if health reports 503. Allow startup time for image pulls. Port conflicts can be resolved by changing only the host-side port. The local service is unauthenticated. Use a trusted single-user machine and keep ports bound to loopback. The private database is optional. Imports check sequence continuity, skip matching events and roll back conflicting historical payloads. The audit endpoint accepts an account and order UUID from an export. Query the private file separately with SQL such as

```sql
SELECT order_id, kind, at_ms, payload FROM audit
WHERE account = ? AND order_id = ? ORDER BY seq;
```

- SQL API docs at http://127.0.0.1:8050/docs
- Prometheus at http://127.0.0.1:9090
- Grafana at http://127.0.0.1:3000/d/quantdesk with anonymous local viewer access

Metrics cover the local SQL service only. File age measures modification time. Verify the latest session from health as well. Docker restarts exited services unless stopped. After a bad snapshot, stop the stack, restore the previous verified file and restart. Keep QD_PASSWORD in the same shell for Compose commands.

```sh
docker compose -f ops/compose.yaml down
```

The existing native C++23 threaded benchmarks, browser WebAssembly matcher and pricing API with internal gRPC remain independent. The paper account runs in JavaScript. No new public RPC endpoint, market-data entitlement or live brokerage is required.
