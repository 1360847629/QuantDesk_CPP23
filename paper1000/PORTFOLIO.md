# Monthly equity portfolio research

This offline study never connects to the running account. In paper1000 use Python 3.12 and keep downloads outside the checkout.

```sh
python -m unittest
work=$(mktemp -d)
(cd "$work" && python "$OLDPWD/portfolio_bars.py")
python portfolio_study.py "$work/daily_equities.json"
```

Yahoo Finance adjusted prices cover 2,508 common sessions from January 2017 to December 23, 2026 (Actions run 51638083825). Opens use the adjusted-to-unadjusted close ratio. The first year supplies lookback history. Each month's first open implements decisions from completed previous sessions. Unchanged holdings carry forward. At the final open all positions close.

- S3 holds the strongest positive 126-session return among ten sector ETFs.
- S4 buys the strongest of AAPL, NVDA, MSFT, TSLA, AMZN and AMD over 63 sessions when it beats both cash and SPY.
- S7 rotates among QUAL, VLUE, MTUM and USMV using positive 126-session return divided by annualized 63-session volatility floored at 1%. These ETFs proxy quality, value, momentum and low volatility. The study does not calculate individual company fundamentals.
- S9 holds cash below the SPY 200-session average or at 30% annualized volatility and above. Otherwise it holds SPY, switching to QQQ when SPY volatility is below 20% and QQQ leads over 63 sessions.

One simulated $1,000 pool funds up to four $4.97 purchases. The $20 daily risk check can reduce subsequent entries. Each rule retains a $25 gross loss allowance. Profits never restore that allowance. The simulator checks opening and closing marks, so gaps may exceed stops. Sales split into orders up to $25. Individual runs use one ticket. Portfolio comparisons use four tickets, including for passive benchmarks. Holdings may appreciate above entry size. The benchmark holds through the period subject to the same daily halt. These runs are alternative scenarios. Their balances cannot be added.

All monetary results in portfolio_results.json are cents. Fees are 10 bp per side, plus either 5 or 15 bp slippage and conservative rounding. Drawdown is peak-to-trough closing equity in cents. Sharpe uses daily account returns, zero cash yield and 252 sessions per year. The 2024 start is an independent sensitivity run on overlapping data, not a fresh validation sample. The monthly rules use rolling history with fixed parameters. No optimization or independent holdout is claimed.

| Scenario | Combined | SPY | QQQ |
|---|---:|---:|---:|
| 2018 start, 5 bp | $44.30 | $41.88 | $69.68 |
| 2018 start, 15 bp | $42.78 | $41.76 | $69.52 |
| 2024 start, 5 bp | $8.15 | $11.76 | $13.24 |
| 2024 start, 15 bp | $7.59 | $11.72 | $13.16 |

The small preselected universe creates selection and survivorship bias. Excluding TSLA from S4 reduced the combined base result to $28.03. Excluding NVDA reduced it to $33.05. Neither beat SPY. Prices, fees and fractional fills are approximations. These historical results are insufficient to justify activation.
