# Reproducing the QuantDesk workstation

## Local preview

Download the **quantdesk-interactive-preview** artifact from a successful pull request check. Extract it and open a terminal in the directory containing desk.html. Run `python -m http.server 8044 --bind 127.0.0.1` and open [the workstation](http://127.0.0.1:8044/desk.html). Use HTTP so the browser can fetch JSON and load WebAssembly. The recorded data remains available if Coinbase or Railway disconnects.

## Native benchmark

Run from a checkout of this branch on Linux or WSL with Git, Python 3 and a C++23 compiler. Use the same artifact for repeat measurements. Set PREVIEW to its extracted directory.

```bash
export PREVIEW="$HOME/quantdesk-interactive-preview"
git clone https://github.com/1360847629/QuantDesk_CPP23.git reviewed
git -C reviewed checkout --detach 09d15775e81f17ae0f1af364bae674ccacd1c84d
g++ -std=c++23 -O3 -pthread -Ireviewed/src src/desk_bench.cpp -o /tmp/desk_bench
python3 - "$PREVIEW/feeds/desk.json" > /tmp/quantdesk-bars.txt <<'PY'
import json, sys
with open(sys.argv[1]) as f:
    bars = json.load(f)["bars"]
for i, symbol in enumerate(["SPY", "QQQ"]):
    for date, *row in bars[symbol]:
        print(i, *row)
PY
for repeat in 1 2 3 4 5; do
  /tmp/desk_bench < /tmp/quantdesk-bars.txt
done
```

One benchmark task processes one historical bar or one pair of synthetic orders. The bar workload replays the last 756 available sessions in a loop, maintaining separate cumulative typical-price × volume, volume and squared log returns per symbol. State resets at the start of each replay. With one worker the symbols interleave. With two workers each owns one stream. The matching test inserts a ten-unit ask at 10001 ticks followed by a crossing bid at 10002. Each worker has its own book. Every fill must execute at the maker price and for the expected maker and size.

Each run uses 4,000 warmup tasks in aggregate, then 100,000 samples. Timings use steady_clock around the individual task. Percentiles are nearest rank over pooled nanoseconds. Throughput divides task count by wall time from release of the worker barrier through joins. Record compiler version, CPU, load and repeated runs before comparing machines. Tiny empty-book round trips favor cache locality. These numbers cannot establish exchange latency, market impact or production capacity.

## Model definitions

- Yahoo Finance chart data supplies US equity and ETF OHLC and volume. The chart uses provider closes. Backtests use adjusted closes. The initial period and final common SPY session appear on the strategies page.
- Each strategy begins at $100,000. Walk-forward selects the largest trailing net ending balance across windows of 20, 60, 120 and 200 sessions, with a 504-session training period and 126-session test blocks. Fixed rules and a continuously invested target start on the same date. Signals use prior prices. Fills use the next close with prior-session liquidity. A 1% participation cap, 2 bp fees, 2 bp slippage and 10 bp times square root of participation apply. Positions carry across folds. No terminal liquidation. Annualization uses 252 sessions and zero cash interest. Results are hypothetical and subject to survivorship bias and data revisions.
- For attribution, regress excess returns on the five daily French factors and momentum. Each variance share equals loading times covariance with excess returns divided by excess-return variance. Residual share completes the sum. Factors have a separate publication lag.
- Deribit BTC calls provide mark implied volatility and reference forwards. Each cell selects the nearest observed strike inside a five-percentage-point strike/forward bucket. Empty buckets remain blank. Black-76 with discount factor one, ACT/365 and 08:00 UTC expiry gives forward delta Φ(d1), gamma φ(d1)/(F σ √T) and one-point vega F φ(d1) √T / 100. The USD-equivalent model excludes inverse settlement and discounting. The separate Cboe listed chain supplies US options, without assuming synchronized quotes for calibration.
- Treasury graphs show the latest complete par curve available in each sampled year. Differences are percentage-point changes multiplied by 100. These are separate from the bootstrapped zero curve calculator.
- Coinbase level2_batch uses absolute size updates after a snapshot. Twelve seconds without a book update triggers the dated fallback and a reconnect after 30 seconds. Quotes use local receipt time. Short-lived network gaps may precede the stale indicator.

## Verification and release

See [the workflow](../.github/workflows/browser-check.yml) for the complete build commands. After extracting a preview and starting the local server, run `python -m pip install playwright`, `python -m playwright install chromium` and `python scripts/check_desk.py http://127.0.0.1:8044/`. The browser test uses controlled messages for snapshot and disconnect behavior. Live availability depends on network and exchange access.

The review workflow has read-only permissions. Only a separately approved merge to main publishes the new site. No API credentials are needed for public datasets. Do not send confidential datasets to the optional cloud calculator.
