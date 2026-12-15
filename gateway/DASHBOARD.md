# QuantDesk private paper account

In the codespaces/paper-readonly Codespace run from the repository root

```sh
git pull --ff-only
python3 -I gateway/dashboard.py
```

Open Ports, verify 8765 is Private, then open its forwarded URL in a new browser tab. Keep it private. This single-user viewer relies on GitHub's port authentication and a trusted workspace. It has no separate password. It reads QD_PAPER_KEY_ID and QD_PAPER_SECRET_KEY from Codespaces secrets. Never share those values. Connections use the Alpaca paper hostname only.

The page reloads every 60 seconds while open. Times are UTC. Equity change compares current equity with last_equity. Open P&L sums unrealized_pl. Orders show at most 50 latest records. Requests are sequential and may reflect slightly different times. A failed refresh removes the snapshot. Use Ctrl+C to stop the server and stop the Codespace when finished. No trading workers are started.
