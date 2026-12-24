# Monthly S4 and S7 comparison

Research only. See PORTFOLIO.md for the data, simulated fills, cash and risk rules. From paper1000 run the tests and replay the same adjusted daily data.

```sh
python -m unittest
python rotation_study.py /path/to/daily_equities.json
```

S4 requires returns above cash and SPY over both 63 and 126 sessions. It buys the largest average excess return among qualifying stocks. S7 ranks factor ETFs by the average of 63, 126 and 189 session returns divided by recent annualized volatility with a 1% floor. The average and at least two component returns must be positive. To reduce switching it keeps the previous eligible selection within 10% of the top score. Each monthly selection uses prior closes. The shorter replay starts with fresh cash and the selection history already available on the start date.

The JSON compares the original plan, each change alone and both changes together. Monetary fields use cents. The excluding field removes one stock from S4 at a time in the full 5 bp replay. Each scenario is separate. The four rules within a portfolio share one simulated balance.

| Portfolio | Net 2018–2026 | Maximum drawdown | Sharpe | Net 2024–2026 |
|---|---:|---:|---:|---:|
| Original | $44.30 | $11.79 | 0.841 | $8.15 |
| S4 revised | $65.79 | $25.14 | 0.705 | $5.22 |
| S7 revised | $43.99 | $11.73 | 0.835 | $8.51 |
| Both revised | $66.00 | $25.19 | 0.708 | $5.71 |

At 15 bp slippage the revised pair earned $64.66 over the full period. Omitting TSLA at 5 bp reduced net profit to $26.02. The $25.19 drawdown is a portfolio decline from a peak across sessions. The strategy loss checks count realized losing exits and limit new entries. They cannot bound a decline from unrealized gains. These are overlapping, previously reviewed samples. No deployment is recommended on this evidence.
