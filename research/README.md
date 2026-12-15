# QuantDesk research lab

[Run QuantDesk in GitHub Codespaces](CODESPACES.md) · Browser access with no local installation

**Windows users** · [WSL 2 setup, daily startup and troubleshooting](WINDOWS_WSL.md)

Run from the repository root on Ubuntu 24.04 or Windows with Ubuntu 24.04 in WSL.
Use Python 3.11+, GCC 13+ and an internet connection for dependency installation.

```sh
sudo apt install build-essential libboost-dev nlohmann-json3-dev libssl-dev python3-dev python3-venv
bash start.sh
```

The launcher creates research/.venv, builds the CLI, creates the stock demo if missing,
installs Python packages, compiles the pybind11 extension for the active interpreter,
generates gRPC stubs and starts both servers. Stop with Ctrl+C. After setup, for a
quick restart without rebuilding, run `research/.venv/bin/python research/app.py`
from the root. Rerun the launcher after native code or dependency changes.

## Local architecture

- http://127.0.0.1:8010/terminal/ serves the original dashboard. Its POST /api/backtest
  streams at most 32 MiB into FastAPI. A worker thread invokes the shared CLI adapter
  with two concurrent jobs and a 60-second subprocess timeout. Temporary uploads are
  removed after execution. The standalone server.py uses this same adapter.
- Choose Analytics lab to reach http://127.0.0.1:8010/ and Backtest terminal to return.
  The standalone terminal and GitHub Pages retain their existing paths.
- GET /api/health checks native module loading, engine and demo availability.
  On failure rerun the build and check that ports 8010 and 50051 are free.
- POST /calculate and /excel validate a mode and ordered values with Pydantic.
  The REST and gRPC handlers share calculate(). The qd module exposes fixed,
  european and risk with the Python interpreter lock released during native work.
  Conversion back to Python occurs after reacquiring the lock.
- These are local services. No cross-origin setup or public hosting is required.

For the test and benchmark commands below first run
`cd research && source .venv/bin/activate`. Select a desk. Changes clear the old result.
Calculate reruns the model. Excel sends a fresh request and downloads a workbook
containing inputs in form order, provenance, metrics and the plotted sequence.
Market snapshots may move between requests. No macros or credentials are required.
The REST schema is at /docs. Keep both ports on loopback. Neither service authenticates callers.

## Data and units

- Treasury fetches the latest complete row for the chosen year from the US Treasury
  daily par yield CSV. Its observation date appears in the result. The first workbook
  input is the year, followed by the eight rates. Missing tenors can push the date back.
- BTC uses the public Coinbase Exchange BTC-USD ticker. Live means a one-time snapshot
  with last trade age from 0 to 60 seconds by local UTC clock. Older or future times
  are flagged stale. This does not establish quote age or provide streaming.
  Feed failures produce an error. No synthetic fallback is substituted.
- Other inputs are illustrative. Use decimal points and comma-separated vectors in
  chronological order. Enter rates and returns as percentage points, e.g. 5 for 5%.
  The native C++ functions instead use decimal rates. Money uses the input currency.

## Methods and interpretation

Curve uses 1, 2, 3, 5, 7, 10, 20 and 30 year par rates. The six-month rate
equals the one-year rate. Interpolate linearly on a semiannual grid. For each
half-year coupon c, D(n) = (1 − c sum(previous D))/(1+c). Reject nonpositive
discount factors. Plot −log(D)/t. The slope measures use par rates in basis
points. This is an approximate macro curve without calendars or day-count adjustments.

Bonds use face 100, semiannual coupons, whole years and settlement on a coupon
date. Parallel yield bumps of one basis point give central price differences,
normalized by price for modified duration and convexity. DV01 is the approximate
gain on a one basis point decline. The 100 bp stress uses full repricing.

Options use European exercise, no dividends, continuous rates and annual volatility.
Greeks use the entered volatility. IV independently bisects the premium over
[0.000001, 5] in decimal volatility. Theta is per calendar day. Rho and vega
are per percentage point. Two workers price 50,000 terminal lognormal draws with
fixed seeds 42 and 43. Normal draws can differ across standard libraries.
Expiry PnL subtracts premium without financing.

Risk minimizes in-sample variance over long-only fully invested A/B weights by
clipping −cov(A−B,B)/var(A−B) to [0,1]. Identical variation gives equal weights.
Volatility is sample standard deviation per observation. Loss is negative return.
VaR uses the smallest worst-first tail covering the requested mass. CVaR weights
the boundary observation fractionally. Shock PnL is the weighted sum of both shocks.
Small samples are illustrative and offer little tail resolution.

Execution treats input prices as equally spaced marks. TWAP assumes equal slices.
VWAP assumes perfect volume foresight. Positive TWAP cost means a more expensive buy.
Separately a synthetic book centers on 100 with five one-cent levels each side,
100 to 500 bid units and 500 to 100 ask units. A marketable buy walks best asks.
Size affects this book only. Quantities aggregate at price, without FIFO.
A separate maker quotes one cent around the mark less 0.002 times inventory,
fills one unit on a next-mark crossing and caps inventory at ten units each way.
The pairs model uses A minus B with a fixed unit hedge and five preceding marks.
Trade against deviations beyond one sample standard deviation and hold for the
next interval. Both strategies omit fees, queue position, borrow and latency.
Neither model routes orders.

## Interfaces and checks

```sh
curl -H 'Content-Type: application/json' -d '{"mode":"Bonds","values":["5","5","10"]}' http://127.0.0.1:8010/calculate
python -m pip install playwright httpx
python -m playwright install chromium
python test.py
./bench
```

POST /excel takes the same object. Mode names match the tabs, values follow field
order as strings. BTC takes an empty array. gRPC uses the same shape.

```python
import grpc, lab_pb2_grpc
from google.protobuf.struct_pb2 import Struct
request = Struct()
request.update({"mode":"Options","values":["100","100","1","5","20","1","10.45"]})
with grpc.insecure_channel("127.0.0.1:50051") as channel:
    print(lab_pb2_grpc.LabStub(channel).Calculate(request, timeout=5))
```

CI verifies the original engine and API, builds the extension, checks numerical
fixtures, exercises both services and reads a workbook. Chromium visits the offline
desks, edits a bond and checks narrow screen overflow. Public feed probes run
separately and are advisory. Inspect the log even when the workflow passes.
The downloadable source artifact expires after seven days. The main branch separately publishes a reviewed revision to GitHub Pages.
Benchmark timings include clock overhead over 100,000 single-thread analytic option
calls. Shared runners are noisy. Compare builds on the same idle hardware.

## Additional simulation desks

Allocation accepts three aligned series of simple returns in percent, a whole
position cap from 34 to 100 percent, three simultaneous shocks and confidence.
It searches every feasible fully invested long-only combination at one percentage
point resolution. The objective is sample variance with smaller squared weights
breaking exact ties. The compounded index assumes costless constant-mix rebalancing.
Weights use the entire sample. The displayed drawdown and tail losses are
in-sample diagnostics. Compare volatility with the equal-weight baseline.

POV takes mid prices, interval volumes, buy size, participation percent, full
spread, impact coefficient and fees (last three in bp). Each fill is the lesser
of remaining quantity and participation times interval volume. Fractional units
are allowed. Price concession in bp equals half spread plus coefficient times
the square root of filled volume share. Fees apply to execution notional.
Shortfall compares spend plus fees plus residual marked at the final mid to
the original order valued at the first mid. Volume and price are contemporaneous
simulated inputs. This model omits queue priority and permanent market impact.

After running test.py from research, open QuantDesk-preview.html offline for
a read-only demonstration. CI packages it and a screenshot as quantdesk-preview.
All values come from example inputs. Market feed tabs and writable fields
are excluded from this portable version.

## Coinbase pairs backtest

The connected dashboard opens on the BTC ticker. Select Pairs (API mode History)
for historical BTC-USD and ETH-USD daily candles. Custom pairs retains the original
Pairs API. Both execution paths are hypothetical. The market feed uses public
Coinbase Exchange candles and discards the current UTC day. Missing dates in the
aligned window stop the calculation. The last available date is shown explicitly.

Inputs in order are replay days, lookback, entry z-score, fee bp and slippage bp.
Standardize yesterday's closing log price ratio against the preceding lookback
window using sample standard deviation. A high signal shorts BTC and buys ETH.
Reverse both legs for a low signal. With zero deviation stay flat. At the next
open allocate half the current equity to each leg, then close at the daily close.
Apply both costs to entry and exit notional. This idealizes fills at candle
boundaries, including signal latency, and assumes short availability with no
funding, borrow or liquidation costs. Initial equity is USD 10,000. The ledger
includes every replay day. Excel downloads recalculate using the latest feed.

## Markets & risk

Open /markets.html on port 8010. [Public markets](https://1360847629.github.io/QuantDesk_CPP23/markets.html) uses dated snapshots regenerated
by the Pages workflow. The private API caches history for one hour, exchange snapshots
for one minute and matching measurements for five minutes. Reopening a desk requests
the latest available file. A missing source is flagged. Streamed rows show their own time.

### Walk-forward evaluation
Use the selector to compare AAPL, MSFT, SPY, QQQ and TLT against SPY. Yahoo Finance
chart data are adjusted daily closes. Each symbol uses the intersection of its dates
and SPY's. The first 200 observations are warmup. Each 504-session training segment
starts flat with USD 100,000. Choose the highest terminal net wealth among 20, 60,
120 and 200-session moving averages. Ties keep the shortest lookback. For each of
the next 126 sessions (or remaining observations), compare yesterday's adjusted
close to its trailing average, including yesterday. Target long above or cash
otherwise, fill at today's close. Carry holdings and cash through retraining.

The trading cap is 1% of previous close times previous volume. Fees are 2 bp,
slippage 2 bp and impact 10 bp times the square root of order dollars divided by
previous dollar volume. Buy size reserves maximum costs. Unfilled requests can recur.
TCA is total modeled costs over traded dollars in bp. Fractional adjusted units
approximate total returns. End positions are marked without forced liquidation.
A closing fill is an assumption. Data incorporate later corporate-action adjustments.
The small surviving universe is selected retrospectively. Walk-forward evaluation
does not remove survivorship bias or guarantee replicable performance.

### Risk
Use 252 sessions per year, sample volatility, zero risk-free rate and daily
simple returns. Sharpe divides mean return by volatility. Sortino uses RMS negative
returns over all days. Information ratio uses active return over tracking error.
All three scale by sqrt(252). Alpha is the annualized arithmetic regression
intercept versus SPY. Beta is covariance over SPY variance. Calmar is CAGR
over absolute maximum peak-to-trough drawdown. Undefined ratios show a dash.
The equal-weight portfolio rebalances daily without costs. Crisis windows use
the first and last common observations inside the specified historical dates.
The 2007–09, February–March 2020 and 2022 windows were selected retrospectively.

### Sources and execution
FRED FEDFUNDS, CPIAUCSL, GDP and UNRATE are revised observations, not vintage signals.
Deribit BTC options use published bid, ask, mark IV and open interest. Coinbase
Exchange REST supplies recorded trades and depth. A browser WebSocket subscribes
to matches or level2_batch on demand, replaces the book from the initial snapshot
and sets absolute sizes on updates. Zero removes a level. A disconnect discards
state on reconnect. The display draws up to 20 levels per side and 100 trades.
No order-level queue or exchange feed latency is inferred from aggregated data.

The pybind11 Matcher accepts limit(buy, increasing_id, price_ticks, lots). Crossing
orders fill at resting prices in price-time priority. Each worker owns its own
book. Cancel and amend operate on resting orders. Margin, broker connections and external order submission are excluded.
Benchmarks report two-thread throughput and insert-plus-cross latency from a
synthetic workload on a shared host. Run python test_markets.py and node test_depth.js
from research after building. For live verification use python verify_markets.py
http://127.0.0.1:8010/ with Playwright and Chromium installed.

## Extended analytics and validation

- Factors fits daily excess returns to Mkt-RF, SMB, HML, RMW, CMA and Mom by least squares.
  [Kenneth French data](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html)
  are converted from percent, including daily RF. Each common pair of closes must be consecutive
  in the factor calendar. The trailing 756 observations (minimum 252) end at the latest common
  date. Alpha is intercept times 252 in percentage points. Signed contributions are exposure
  times covariance of the factor with excess return divided by total variance. Adding residual
  variance share reconciles to 100%. This descriptive regression uses revised data, separate
  from the strategy evaluation. The highlighted end date can precede the last equity price.
- US options uses [Cboe Options symbol data](https://www.cboe.com/us/options/market_statistics/symbol_data/)
  for unexpired reported series on seven stocks and two ETFs. Quotes in USD per share, volume
  in contracts. Zero and missing quotes appear as dashes. The UTC timestamp is retrieval time.
  It cannot establish quote age. A missing strike is not evidence of zero trading.
- C++23 stream.cpp opens a TLS-verified Coinbase Exchange connection. build.sh compiles it when
  Boost, OpenSSL and nlohmann-json headers are installed. Rebuild the development container after
  updating. The private Depth tab uses /native/BTC or /native/ETH when the binary is available.
  Each viewer owns a fresh process and book, with stale disconnect and automatic resubscription.
  GitHub Pages uses the browser feed. No native orders or credentials go to an exchange.
- qd.Matcher.limit accepts GTC, IOC, FOK and POST. market cancels unfilled quantity. A crossing
  POST raises ValueError. FOK prechecks visible size. cancel returns canceled lots. amend takes
  a new remaining quantity. A same-price decrease keeps priority. Repricing or increasing size
  rejoins the queue at the back. Use remaining(id) for open lots. IDs increase for new orders.
  One owner per book. No external routing or account model.
- refresh.py checks the source windows, instrument coverage and factor reconciliation before
  deployment. The public manifest records run ID, attempt, trigger and SHA-256 digests.
  Verification fetches the public JSON after deployment and compares all three byte hashes.
  Retrieval times differ from economic observation dates. A failed build leaves older files
  visible. Check the timestamp before use.

### Reproduce a release check

From research run `python test_markets.py`, `python test_stream.py` and
`python markets.py /tmp/qd-feeds` after building. Use
`python refresh.py build /tmp/qd-feeds` to test the data age checks and
integrity manifest. The public workflow verifies remote hashes against the
same workflow run and attempt. Its trigger (push, schedule or workflow_dispatch)
is visible in [refresh.json](https://1360847629.github.io/QuantDesk_CPP23/feeds/refresh.json).
Scheduled rebuilds target 02:37 UTC daily. A timestamp describes a completed
build, not an exchange guarantee. The checks allow eight days for adjusted
closes, 150 days for French factors, 125 days for monthly series and 245 days
for quarterly GDP. They cannot establish bid or ask age from the Cboe CSV.

The Matching order simulator on Pages compiles this branch's matching.hpp
with main's src/order_demo.cpp. Its tab-local example book is distinct from
the exchange market depth. To exercise FIFO, place two sell orders at the same
price with increasing IDs, then buy at that price. Reset discards the tab's
local test book. The recorded lifecycle table is a separate example.
