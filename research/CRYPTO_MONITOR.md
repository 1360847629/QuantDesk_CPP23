# Cloud price monitor

Run the existing Dockerfile.cloud with one Uvicorn worker. Set QD_CRYPTO_MONITOR=0 and restart to disable. No credentials, database, account access or orders. Each process subscribes once to Coinbase Exchange ticker_batch for BTC-USD and ETH-USD. Updates arrive on changes at five-second intervals. Only the latest value per pair is retained in RAM.

GET /api/crypto/status reports USD last trades and process-local counters. Check each product's status. A connected socket alone does not prove fresh prices. Missing exchange timestamps are explicitly flagged. A disconnected socket or ages over 30 seconds are stale. The monitor retries after disconnects or 60 seconds of silence with exponential backoff capped at five minutes. The independent /api/health endpoint checks pricing only.

Sleep, provider restrictions, quota exhaustion and restarts can interrupt coverage. No backfill. Compare uptime_seconds, events and failures with Railway's metrics before assessing continuity. This workload consumes CPU, RAM and network allowance even without dashboard visitors. No external wake-up jobs.
