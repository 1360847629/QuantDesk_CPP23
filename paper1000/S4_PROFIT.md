# S4 profitability study

The trend and hold combination recovered $1.22 of the $4.68 gap between volatility-adjusted and original S4, with the same $7.34 maximum drawdown as volatility-adjusted S4. Treat this as a research candidate. The combination was tested after seeing the individual results and the recent window overlaps the full sample.

## Standalone S4

January 2018 through December 23, 2026, with 10 bp fees and 5 bp slippage per side. Recent runs start in January 2024. The 15 bp column increases only slippage.

| Ranking | Net | Max drawdown | Sharpe | Closed trades | Net at 15 bp | Recent net |
|---|---:|---:|---:|---:|---:|---:|
| Original | $35.40 | $8.73 | 0.868 | 39 | $34.92 | $4.19 |
| Volatility adjusted | $30.72 | $7.34 | 0.879 | 41 | $30.24 | $5.53 |
| Partial volatility adjustment | $28.89 | $7.34 | 0.808 | 45 | $28.38 | $4.81 |
| Downside risk adjustment | $23.40 | $7.22 | 0.797 | 46 | $22.87 | $5.31 |
| Volatility plus trend | $31.34 | $7.34 | 0.919 | 38 | $30.89 | $5.53 |
| Volatility plus hold | $31.86 | $7.34 | 0.909 | 38 | $31.40 | $5.43 |
| Volatility plus trend and hold | $31.94 | $7.34 | 0.935 | 36 | $31.50 | $5.43 |

Each month S4 requires 63-session return above both zero and SPY. The adjusted rule divides excess above this hurdle by annualized 63-session volatility with a 1% floor. Partial adjustment uses its square root. Downside uses annualized root mean square of negative daily returns with positive days counted as zero and the same floor.

The trend filter requires the prior close above the 200-session average. The hold rule retains the previous monthly signal only if eligible and scoring at least 90% of the leader. This uses signal history even before a recent run begins. The risk checks still control actual entries.

Removing NVDA cuts the combination's net to $22.38. Removing TSLA cuts it to $23.16. Removing AMD puts it behind the adjusted rule ($29.82 versus $33.31). Six preselected stocks and 36 closed trades provide limited evidence.

## Portfolio impact

With S3, trend-filtered S7 and S9 held fixed, replacing adjusted S4 with the combination raises net from $38.93 to $40.96 and Sharpe from 0.846 to 0.901. Maximum drawdown stays at $9.20. The recent portfolio gains $9.42 versus $8.96 even though standalone S4 slips by $0.10. The shared daily budget can change other entries. Original S4 with those same companions earns $44.78 with $10.94 drawdown.

## Reproduction

Use the [same bars](S4_S7.md) and [simulator assumptions](PORTFOLIO.md). The historical $1,000 pool and $4.97 maximum entry per strategy are unchanged. From paper1000 run

```sh
python -m unittest test_s4_profit test_s4_s7
python s4_profit.py /path/to/daily_equities.json
```

[Full results](s4_profit_results.json) express money in cents. Keys combine starting year and slippage in basis points. Exclusions use the full period and 5 bp slippage. No account or deployment changes.
