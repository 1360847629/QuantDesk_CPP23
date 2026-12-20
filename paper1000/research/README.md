# V3 offline paper comparison

Run from paper1000 with Python 3.12 and websockets 16.0.

    python -m unittest
    python -m research.v3 BTC.json ETH.json

Supply two Coinbase Exchange 60-second candle arrays [unix_open_time,low,high,open,close,volume]. The runner discards the newest potentially incomplete bar and requires continuous synchronized data. Run as a separate process because the stress test temporarily changes module cost constants. All three accounts use disposable SQLite databases in memory. No network, live ledgers, or broker orders are required.

V3 waits for a second higher close after a breakout, or an initial recovery following a two-standard-deviation dip. A movement filter requires more than 1.25 times round-trip friction and twice estimated volatility. This screens historical prices, without forecasting profitability. Decisions use 21 prior closes and simulate execution on the following close. Each position is limited to the smaller of $150, 15% of equity and $0.15 divided by estimated minute volatility. Exits include trend failure, mean recovery, profit targets, a 0.6% position loss signal, elevated volatility or 45 minutes elapsed. A 30-minute cooldown follows any final exit. The shared engine retains the $20 UTC daily and $50 cumulative account stops, $200 order and $300 asset caps and isolated $99,000 reserve. Delayed fills can overshoot loss thresholds.

## December 19 replay

Saved Coinbase BTC-USD and ETH-USD candles from December 19, 2026, 10:15–16:03 UTC by minute opening time after removing the last partial minute. Each strategy starts with $1,000 and makes 328 decisions. The base costs are 10 bp fees and 5 bp slippage per side. Net results include open positions at the final close without hypothetical liquidation charges.

| Version | Net P&L | Fees | Fills | Max drawdown |
|---|---:|---:|---:|---:|
| V1 | -$17.69 | $12.38 | 65 | 1.78% |
| V2 | -$1.36 | $0.74 | 4 | 0.14% |
| V3 | -$0.84 | $0.30 | 2 | 0.08% |

V3 lost its only completed trade. It held cash in the last quarter and when costs doubled. Cash alone outperformed every strategy at base costs. The two quarter-block replays reset cash and include earlier bars for warm-up. This sample was already used for V2, so these are exploratory checks, not independent validation. No promotion recommended. Test unchanged parameters on longer unseen data with more volatility regimes. See results.json for unrounded results. The input files are local and not bundled.

Input SHA-256 checksums

    40253d43034c8c2b8ae3378ba370344b8e01d1ea424294a5af5cde7f149daf76  BTC.json
    9813ef24534a50ae18d8accc30f17eb204121ca3c62a88334c6990923e3c0d9b  ETH.json
