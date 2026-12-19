# Coinbase spot paper simulator

From paper1000 with Python 3.10+ and curl on PATH, run

    python -m unittest -v
    python simulator.py run

Use one foreground worker per directory. Stop with Ctrl+C and restart with the same directory. Each command accepts --directory PATH (default ~/.quantdesk). Keep this directory on persistent storage. Run `python simulator.py report` for the last committed account or `python simulator.py replay` for a separate historical run. Use a new directory for an independent replay. Query the trades table in paper1000.sqlite or replay.sqlite for fills. Times are UTC Unix seconds. Heartbeats go to stdout every 30 seconds plus fetch time.

Only public Coinbase Exchange candle GETs are used. The $99,000 reserve is informational and never enters the independent $1,000 ledger. No broker keys, transfers, shorting or leverage. The worker waits for synchronized minute closes less than 90 seconds old and skips missed intervals. Replay excludes the newest potentially partial bar.

A breakout above the prior 20 closes and 0.1% above their mean buys momentum. A dip below the mean by over two population standard deviations and over 0.1% buys mean reversion. Exit on crossing the mean in the opposite direction. Simulated fills use the following close with 5 bp adverse slippage and 10 bp fees. Each entry spends up to $200 including fees. One position per asset. Trim above $300 at observed closes and split exits into at most $200 per fill.

Equity includes open positions. A $20 loss from the previous UTC day's last observed equity triggers liquidation and a pause until the next UTC day. A $50 loss from inception permanently stops that ledger. Gaps, outages and costs can cause overshoots. No website or deployment changes are needed.
