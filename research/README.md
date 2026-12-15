# QuantDesk research lab

[Run QuantDesk in GitHub Codespaces](CODESPACES.md) · Browser access with no local installation

**Windows users** · [WSL 2 setup, daily startup and troubleshooting](WINDOWS_WSL.md)

Run from the repository root on Ubuntu 24.04 or Windows with Ubuntu 24.04 in WSL.
Use Python 3.11+, GCC 13+ and an internet connection for dependency installation.

```sh
sudo apt install build-essential python3-dev python3-venv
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
The downloadable source artifact expires after seven days. No deployment is configured.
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
