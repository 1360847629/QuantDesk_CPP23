# QuantDesk | Streaming and execution studies

## Private setup

Use a trusted Linux workspace on this branch, Python 3.12 and a private Codespaces port. Keep the two paper secrets configured as described in [the dashboard guide](../gateway/DASHBOARD.md). Never put key values in a source file, notebook or command. From the repository root in a separate terminal, run

```bash
python3 -m venv "$HOME/qd-stream"
"$HOME/qd-stream/bin/python" -m pip install -r gateway/stream-requirements.txt
"$HOME/qd-stream/bin/python" -I gateway/stream.py
```

Start the private viewer in a second terminal with the command below. Keep port 8765 **Private**. Open Market watch. Stop both processes using Ctrl+C before stopping the workspace.

```bash
python3 -I gateway/dashboard.py
```

The optional collector subscribes to trades and quotes on the [Alpaca IEX stream](https://docs.alpaca.markets/us/docs/real-time-stock-pricing-data). Subscription requires a paper account with data access. Concurrent connections may be limited. A connection or provider error resets the series and triggers retry after 1 to 60 seconds. No gap backfill is performed. Quote age and connection health are separate. An idle market can have no recent quotes.

The viewer refreshes every ten seconds and retains its own REST IEX table. Streaming diagnostics use the latest private file in ~/.quantdesk. Event age is the local receipt time minus the event timestamp, rounded up to zero for small negative offsets. Its 95th percentile covers at most 2,000 observations. Throughput counts the last ten seconds up to 50,000 events. Error counts cover reconnects. These are local diagnostics, not measurements of exchange latency.

### Optional PostgreSQL storage

Set the private QD_DATABASE_URL secret to a PostgreSQL connection string for a dedicated database under your control. Use an existing local PostgreSQL instance or a local container. No hosted database is required. Keep the database on a private network, limit privileges to the dedicated schema and configure storage limits. Restart the collector after setting the secret. Without that variable it writes a status snapshot only. With it, a batch commits after roughly one second or 500 events. Database failure stops ingestion. Restore connectivity and restart. A crash may lose the current batch. Do not use this research collector as a lossless archive.

Full JSON events use a SHA-256 fingerprint for duplicate suppression. A symbol and descending time index supports recent event retrieval. This example uses an indexed predicate.

```sql
EXPLAIN ANALYZE SELECT event_time, payload->>'p' AS price
FROM qd_ticks WHERE symbol='SPY' AND kind='t'
ORDER BY event_time DESC LIMIT 100;
SELECT symbol, count(*) AS events, max(event_time) AS last_seen
FROM qd_ticks GROUP BY symbol;
SELECT session, seq, symbol, side, price, cash FROM qd_fills ORDER BY session, seq;
```

## Case 1 • Signal timing and liquidity

Local simulation is off by default. The optional --simulate flag is confined to an isolated in-memory strategy with no order transport. It never modifies an Alpaca account. Each session starts fresh with hypothetical USD 100,000. It tracks up to one share per symbol. A midpoint move above 10 basis points over 20 quote intervals schedules a buy. A move below minus 10 schedules a sale. The next valid quote within five seconds supplies the ask or bid. No same-event fills. A disconnect discards pending signals, and quotes older than five seconds cannot fill. The loss stop uses UTC session marks and halts new buys at a USD 100 decline. No fees, queue priority or exchange impact are modeled. This is independent of private order previews and the earlier gateway.

On the public Execution tab, compare 2,000 simulated buy shares under both routing modes. VWAP fills all shares in this example. Best net costs about 1.28 bp against simulated market VWAP versus 1.70 bp using Venue A. Iceberg fills only 1,940 shares with best-net routing. Its 0.80 bp cost ignores the residual. This is why comparing only transaction costs can favor a strategy with insufficient fills. Run node scripts/test_execution.js to exercise both sides across six sizes. The two venues, volume curves and prices are deterministic examples, with no exchange or broker routing.

## Case 2 • Forecast validation

Forecast uses the same five-asset public adjusted closes as Portfolio. For each of the final 60 sessions, train a fresh ridge model on already observed next-day returns. Standardization uses training data only. Features per asset are one-, five- and twenty-session returns plus trailing daily volatility over 21 returns. The model fixes the penalty at 10. Compare mean absolute error against a zero-return baseline before interpreting directional performance. The data are a short, fixed universe and the test is not a profitability estimate. A 50% shock to one equally weighted asset on the final day of an otherwise flat panel must produce a 10% portfolio loss. The report test checks this independently of the browser.

## Case 3 • Queue latency

The C++23 single-producer/single-consumer ring keeps 256 reusable event slots, with separate cache-line alignment for read and write indices. Release and acquire operations transfer ownership. Backpressure retries on a full queue. The consumer validates 200,000 sequence numbers. Timestamps include residence in the queue after successful enqueue begins, but exclude failed attempts. Throughput includes startup. Compare p50 and p99 on the same hardware. A shared CI runner is unsuitable for production latency claims. Reproduce with

```bash
g++ -O3 -std=c++23 -pthread src/handoff.cpp -o /tmp/qd-ring
/tmp/qd-ring
```

For build and release checks see the browser and stream workflows. The 252-session reports are regenerated from public data only on each successful website build. They use equal daily rebalancing before costs. Personal balances, keys, fills and captured feed data are excluded.
