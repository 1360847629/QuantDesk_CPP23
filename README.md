# QuantDesk | Quantitative research workstation

[IEX capture, PostgreSQL, execution and three technical case studies](docs/stream-research.md)

[Trading, experiments, private journal import and monitoring](docs/paper.md)

C++23 · Python · WebAssembly · FastAPI · gRPC · GitHub Actions

[Workstation](https://1360847629.github.io/QuantDesk_CPP23/desk.html) · [Backtesting](https://1360847629.github.io/QuantDesk_CPP23/) · [Pricing](https://1360847629.github.io/QuantDesk_CPP23/analytics.html) · [Markets](https://1360847629.github.io/QuantDesk_CPP23/markets.html) · [Reproduce the results](docs/workstation.md)

QuantDesk combines exchange data, historical simulations and native performance measurements in a browser. It never submits orders. The workstation link becomes available when this branch is published to Pages.

## Two-minute walkthrough

1. Open **Overview**, choose AAPL and inspect a daily candle. Compare the dated US equity prices with the timestamp and live or snapshot label on Coinbase depth.
2. Open **Strategies** and compare walk-forward selection with fixed windows and buy-and-hold. Export the daily NAV series to audit a drawdown.
3. Choose **Factors** to inspect signed contributions to variance. Switch to **Volatility** and select a BTC call to inspect strike, mark IV and modeled Greeks.
4. In **Performance**, compare matching latency with bar replay. The [example CI run](https://github.com/1360847629/QuantDesk_CPP23/actions/runs/49587546331) measured 7.03 million validated order pairs/s with one worker and 11.38 million with two independent books. These single-run CPU numbers exclude networking and may vary substantially.
5. Open **Architecture** to inspect each component. For a numerical check, choose Bonds in Pricing and use 5% coupon, 5% yield, 10 years. Both local and cloud calculation should give 100 for a face value of 100.

## Implementation map

| Component | Code | Verification |
|---|---|---|
| Interactive terminal | [desk.js](web/desk.js) | [Browser tests](scripts/check_desk.py) |
| Market and strategy pipeline | [desk_data.py](scripts/desk_data.py) | Aligned dates, positive OHLC, Greek reference values |
| Matching and replay benchmarks | [desk_bench.cpp](src/desk_bench.cpp) | Maker ID, price, quantity, percentile ordering |
| Analytics | [Browser and cloud routing](scripts/interactive.js) | [Real API comparisons](scripts/check_railway.py) |
| Cloud service | [FastAPI gateway](https://github.com/1360847629/QuantDesk_CPP23/blob/cloud/quantdesk-api/research/cloud_api.py) | [Service checks](https://github.com/1360847629/QuantDesk_CPP23/blob/cloud/quantdesk-api/.github/workflows/cloud-api.yml) |

The Pages build checks out [reviewed analytics](https://github.com/1360847629/QuantDesk_CPP23/tree/09d15775e81f17ae0f1af364bae674ccacd1c84d) at a fixed revision. The cloud service uses its own branch. The following instructions describe the original standalone terminal.

## Markets and strategies

Use **Research → Market** to select stocks or spot crypto. Both support single-instrument CSV replay or a synthetic minute dataset. The stock preset annualizes with 98,280 periods and the continuous crypto preset with 525,600. Set this explicitly for daily or other data. The stock demo generator uses evenly spaced minutes and does not implement an exchange calendar.

| Strategy | Entry | Exit |
|---|---|---|
| Moving average crossover | Fast mean above slow mean | Fast mean at or below slow mean |
| Mean reversion | Close more than 2% below slow mean | Close reaches or exceeds slow mean |
| Price momentum | Close exceeds oldest close in slow window | Close at or below that oldest close |

Every signal waits for a complete slow window and trades at the following close. The optional last CLI argument selects `crossover`, `reversion`, or `momentum`. The original CLI defaults to crossover.

Use **Options** for long calls, long puts, and bull call debit spreads. Change the strikes, entry premiums, and underlying settlement price, or replay completed positions from CSV using the supplied template. Each row represents one standard 100-share contract per leg. The spread assumes the same underlying and expiration on both legs. The calculator assumes settlement at intrinsic value and omits fees, early exercise, assignment timing, and historical option-chain pricing. Summed P&L assumes independent funding of every trade.

Run `python tests/test_strategies.py` and `node tests/test_options.js` for signal timing, payoff boundaries, and replay checks. Both dashboards work locally with the bundled examples. Cloud persistence, live feeds, and brokerage execution are outside this release.

## What works

- Stream a single-instrument `date,close` CSV, keeping bounded rolling windows rather than the complete dataset.
- Backtest a long/cash moving-average crossover with next-observation fills, fees, and slippage.
- Compute net return, annualized Sharpe, running-peak drawdown, exposure, fees, and a cost-free buy-and-hold benchmark.
- Upload your own CSV, tune parameters, switch between equity/price/drawdown charts, inspect fills, and export JSON.
- Process large files through the command line; chart samples and the fill ledger stay bounded.

## Quick start — Windows PowerShell

Prerequisites: Python 3.10+ and a C++23 compiler (`g++`) on PATH. No Python or JavaScript packages are needed.

Extract the archive, open PowerShell in the extracted `quantdesk` directory, then run:

```powershell
New-Item -ItemType Directory -Force build
 g++ -O3 -std=c++23 -Wall -Wextra src/engine.cpp -o build/engine.exe
python scripts/generate.py
python server.py
```

Open `http://127.0.0.1:8765` in your browser. Stop the server with Ctrl+C.

Check prerequisites with `g++ --version` and `python --version`. If your Python installation uses `py`, replace `python` with `py`. The included Linux binary will not run on Windows; compile `engine.exe` as above.

## Linux / macOS

```sh
make demo
make test
python3 tests/test_api.py
python3 server.py
```

Without Make: `mkdir -p build`, then compile using `g++ -O3 -std=c++23 src/engine.cpp -o build/engine` and run the Python commands above.

## Dataset contract

```csv
date,close
2026-01-02T09:30:00,100.00
2026-01-02T09:31:00,100.25
```

Use exactly these two columns, ordered unique consistently formatted ISO timestamps, finite positive prices (up to 1e12), and one instrument per file. No quoted CSV fields, missing fields, or additional columns. The importer compares timestamp text, so normalize time zones before import. Use consistently adjusted prices; splits and dividends are not adjusted by the engine.

The bundled demo is **synthetic**, generated deterministically with seed 42. It is not historical market data. For real data, obtain licensed OHLCV data, retain timestamp and adjusted close, rename the columns, and document source, adjustment policy, and frequency. Large financial datasets on Hugging Face have individual licensing and quality constraints; no external data is silently downloaded.

Set periods per year to match the input: 252 for daily sessions, or 98,280 for 252 × 390 US session minutes. The engine does not infer frequency or skip gaps.

## CLI and large-file benchmark

```sh
./build/engine data/demo.csv 20 80 100000 2 1 98280 > results.json
python3 scripts/generate.py --rows 1000000 --output data/million.csv
python3 scripts/benchmark.py data/million.csv --output benchmark-local.json
```

Arguments: input file, fast window, slow window, initial capital, fees in basis points, slippage in basis points, periods per year. On Windows use `build\engine.exe` in place of `./build/engine`.

The included `benchmark.json` records one run on the development Linux machine: **1,000,000 synthetic rows / 30.68 MB**, about **0.231 seconds** in the engine, roughly **4.34 million rows/second**. Wall time was about 0.239 seconds. This is a single-run CSV analysis benchmark, not a claim about live-trading latency. Hardware, file cache, compiler flags, prices, and strategy parameters affect results. Reproduce it on your computer before citing your own performance.

Memory complexity is O(slow window + chart sample limit + retained fill limit), independent of file length. Charts retain approximately 2,000 samples and the ledger retains the latest 200 fills. Peak drawdown is computed across all rows even when a chart misses a brief trough. The browser limits uploaded files to 24 MiB, the HTTP adapter limits JSON requests to 32 MiB, and analysis requests time out at 60 seconds; the CLI supports larger datasets.

## Trading rules and accounting

1. Warm up both moving averages. Signal long when fast SMA > slow SMA; otherwise signal cash.
2. Execute the previous observation's signal at the current close. A signal cannot fill using the same observation that generated it.
3. Buys fill at close × (1 + slippage), sells at close × (1 − slippage). Charge fees on fill notional. Buy quantity accounts for fees so cash never goes negative.
4. Fractional units are supported; invest all available cash. No shorting or leverage.
5. Mark open positions to the final close; there is no forced final sale or hypothetical exit fee.
6. Sharpe uses mean periodic equity return / sample standard deviation × sqrt(periods per year), with zero risk-free rate. Zero-variance Sharpe is returned as 0 by convention.

A synthetic constant-price or hand-calculated dataset is useful for testing accounting. Return excludes dividends, financing, taxes, market impact, liquidity limits, partial fills, and spread dynamics. The buy-and-hold benchmark excludes costs.

## Verification

```sh
python3 tests/test_engine.py
python3 tests/test_api.py
node --check web/app.js
```

Node is optional and used only for the JavaScript syntax check. Seven engine tests compare the C++ results with a separate Python implementation and cover next-observation fills, flat prices, invalid data, bad windows, and bounded retention. Four API tests exercise the actual HTTP adapter, C++ executable, uploads, errors, and static assets. Floating-point comparisons allow for JSON serialization precision. Browser visual behavior has not been automatically verified in this environment.

## Architecture

```text
Browser dashboard (HTML/CSS/JavaScript)
    → local HTTP adapter (Python standard library)
        → C++23 executable (CSV ingestion, strategy, accounting, metrics)
            → bounded JSON response
```

`src/engine.cpp` holds deterministic business rules independent of networking. `server.py` validates request limits, creates temporary files, and launches the executable without a shell. It listens only on loopback and allows two concurrent analyses. This is a local development server, not an authenticated production service. Do not expose it directly to the Internet.

## Open-source foundations and future extensions

The standalone CLI uses the C++ standard library. The Pages build and cloud service have separate dependencies. Possible extensions:

- [QuantLib](https://github.com/lballabio/QuantLib): option valuation and quantitative finance methods.
- [DuckDB](https://github.com/duckdb/duckdb): analytical SQL and Parquet ingestion for multi-instrument research.
- [Lightweight Charts](https://github.com/tradingview/lightweight-charts): richer financial charting.

These are references, not integrated dependencies. Preserve attribution and check each project's license if adding them. The current charts use the browser Canvas API.

License: MIT; see LICENSE.
