# S4 diversification and trailing exits

Run from paper1000 using the same daily file as PORTFOLIO.md and ROTATION.md.

```sh
python -m unittest
python diversification.py /path/to/daily_equities.json
```

All scenarios replay the revised S3/S4/S7/S9 portfolio. Each has one isolated $1,000 pool. The original S4 buys up to $4.97 of one qualifying leader. The split rule buys up to $2.48 each of the two strongest eligible stocks. When only one qualifies, the other slot stays in cash. Both positions share the same cumulative $25 loss allowance, reserving open basis before a new buy. Positions that still qualify retain their shares, so the split applies to purchases only. The half-size comparison uses the top stock alone at $2.48.

The trailing rule marks each S4 holding from its entry open and subsequent closing highs. A 15% closing decline from that peak triggers a sale the next session at the open, with no same-day re-entry. Gaps can increase losses. No live worker changes are required or included.

| Scenario | Net USD | Max closing drawdown USD | Sharpe | 2024 start net USD |
|---|---:|---:|---:|---:|
| Prior | 66.00 | 25.19 | 0.708 | 5.71 |
| Half size | 37.58 | 12.70 | 0.694 | 5.05 |
| Split | 43.39 | 12.70 | 0.765 | 6.22 |
| Trailing only | 31.77 | 6.66 | 0.786 | 3.55 |
| Split and trailing | 25.24 | 5.61 | 0.753 | 5.17 |

The base simulation covers January 2018 through December 23, 2026 with 10 bp fees and 5 bp slippage per side. The 2024 start uses an independent historical account on overlapping data. Higher slippage and one-stock exclusions are included in the JSON, in cents. The split gained $5.81 over half size at the same maximum drawdown. Its profit fell to $23.46 without TSLA. No variant established an advantage on unseen data.
