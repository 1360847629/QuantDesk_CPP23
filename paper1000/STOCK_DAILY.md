# Daily US equity research

This branch adds two stock rules. Neither strategy is connected to the Railway worker or a brokerage. The code uses daily sessions and simulates fractional shares. The account is in memory. No private ledger is read or written.

## Signals

The watchlist is AAPL, NVDA, MSFT, TSLA, AMZN and AMD. Both rules require SPY above its 200-session mean and the stock above its 100-session mean.

- Momentum ranks positive returns from 63 sessions ago to five sessions ago, requiring a close above the 20-session mean. Exit below the 20-session mean or after 20 sessions.
- Pullback selects the largest three-session decline of at least 4% with two consecutive down closes. Exit at the five-session mean or after five sessions.

The decision uses data through the preceding close. Both rules exit on a 5% closing loss from entry or a failed SPY filter. Fills occur at the next available session open, including after overnight gaps. Stops cannot guarantee an exit price. The last opening auction closes residual positions for valuation.

## Capital and costs

One $1,000 simulated cash pool per isolated scenario, with no resets within that scenario. Neither rule accesses reserves or uses leverage. One position per rule. Momentum gets priority on a tie and the other rule may choose another symbol. Exits precede entries. Same-day re-entry in a sold symbol is excluded. The simulator inherits the $25 order cap and limits buy notional to $9.97. A $20 daily stop checks open and closing marks. The $25 cumulative loss allowance counts losing exits without offsetting wins. Entries shrink to fit remaining risk and stop below $1. Daily bars cannot measure intraday risk breaches.

The simulator charges 10 basis points per side with conservative cent rounding and 5 or 15 basis points of execution slippage per side. The SPY benchmark buys two $9.97 tickets at the first open, holds to the final open and applies the same cost assumptions. Cash earns zero. SPY has more time invested. This comparison does not match average exposure.

## Reproduction

Run in paper1000 with Python 3.12. Keep downloaded market data outside the repository.

```sh
python -m unittest
work=$(mktemp -d)
(cd "$work" && python "$OLDPWD/stock_bars.py")
python stock_replay_daily.py "$work/daily_equities.json"
```

Yahoo Finance daily chart observations from 2017-01-03 through 2026-12-23 include 2,508 aligned sessions per symbol. The open is scaled by the adjusted-close to close ratio. Adjusted prices approximate reinvestment and differ from actual tradable prices. Dates follow New York time. The script rejects mismatched sessions. All symbols could share a missing date. Provider revisions can change results. The original data collection was GitHub Actions run 51634104333.

## Findings

All monetary fields in stock_daily_results.json are in cents. The first two records carry risk counters continuously from January 2018. The last two are independent sensitivity tests starting in January 2024. Never combine those balances. These are historical simulations on a handpicked current watchlist. Selection and survivorship bias limit generalization.

| Period | Slippage per side | Combined net | SPY net |
|---|---:|---:|---:|
| 2018–2026 | 5 bp | $15.47 | $42.00 |
| 2018–2026 | 15 bp | $11.87 | $41.90 |
| 2024–2026 | 5 bp | $14.75 | $11.84 |
| 2024–2026 | 15 bp | $12.49 | $11.78 |

In the continuous base run, momentum realized $13.09 over 129 trades and pullback $2.38 over 145 trades. Maximum closing drawdown was $7.09. Momentum used $24.02 of its gross loss allowance by May 2, 2024. That left less than the minimum ticket, even though the strategy had a positive net result. The shorter comparison starts with unused risk allowances. It is not an independent validation or a continuation of the longer account.
