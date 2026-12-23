# QuantDesk private paper account

In the codespaces/paper-readonly Codespace run from the repository root

```sh
git pull --ff-only
python3 -I gateway/dashboard.py
```

Open Ports, verify 8765 is Private, then open its forwarded URL in a new browser tab. Keep it private. This single-user viewer relies on GitHub's port authentication and a trusted workspace. At startup set a unique password of at least 16 characters at the hidden prompt, or configure QD_OWNER_PASSWORD as a personal Codespaces secret. Never use a broker key as the password. Sign in on the private forwarded page. Sessions expire after 15 minutes or when you sign out or restart. Use a trusted, dedicated browser profile. Keep port 8765 private. It reads QD_PAPER_KEY_ID and QD_PAPER_SECRET_KEY from Codespaces secrets. Never share those values. Connections use the Alpaca paper hostname only.

The page reloads every 60 seconds while open. Times are UTC. Equity change compares current equity with last_equity. Open P&L sums unrealized_pl. Orders show at most 50 latest records. Requests are sequential and may reflect slightly different times. A failed refresh removes the snapshot. Use Ctrl+C to stop the server and stop the Codespace when finished. No trading workers are started.

## Private research and order review

Market watch polls the latest IEX bid and ask for AAPL, MSFT, NVDA, TSLA, AMZN, META, GOOGL, SPY, QQQ, IWM, DIA and TLT every ten seconds while that view is open. These are single-venue snapshots. The server labels crossed, missing or older-than-30-second quotes. IEX availability depends on the account. No synthetic price is substituted on a feed failure.

Risk & signals refreshes once per minute. It uses the latest common completed session, compares close to 20 sessions ago, and standardizes price or the SPY/QQQ log ratio against the preceding 20 observations. A move below minus one standard deviation triggers the reversal rule. A spread beyond one standard deviation favors the relatively weaker leg. These descriptive rules have no automatic order connection. Portfolio statistics use available daily equity observations over one year, skipping missing and leading zero observations. They do not correct for deposits or withdrawals.

Order preview checks proposed whole-share DAY limits for SPY, QQQ, AAPL, MSFT or TLT. For edits, supply the broker order UUID from Alpaca. Only unfilled limits are replaceable. A working order for the same instrument blocks another ticket. A price change can affect broker priority.

The preview includes remaining buy limit commitments in cash and gross exposure checks. The $100 stop measures equity decline from the previous close. It blocks new purchases while breached. Sales require sufficient inventory. Cancellations remain available without a quote. The checks do not liquidate, cancel existing orders automatically, latch intraday losses, cover concurrent broker activity, guarantee the cash floor after fees, or prevent losses from market movement. The earlier standalone gateway service has separate controls and is not started by the dashboard.

The private HTTP server can preview tickets only. The disconnected Python adapter defaults to disabled and is tested with injected mock transports. There is no credentialed order test, automatic execution or background scheduler. Do not connect the adapter to unattended strategies. Before any future submission, reconcile pending orders and account state, serialize approvals, and retain broker IDs to resolve ambiguous responses.

The optional public Monitoring tab reads public benchmark snapshots and measures manual API health requests from the browser. Sample success is local to that tab and does not estimate historical uptime. It does not request private account data or contact Grafana or Prometheus.
