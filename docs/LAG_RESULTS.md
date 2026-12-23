# What a 200 ms clock change does to a measured displacement

![Two panels show the effect of assuming the wrong report age](metrics/lag_918.png)

The [lag sensitivity analysis](LAG_SENSITIVITY.md) used 680 simulated analytical stations. Each point on the pooled curve combines four abrupt changes in nine settings, or 24,480 opportunities. These settings reuse the same paths. The archive contains [391,680 repeated measurements](metrics/lag_918/summary.csv), across both true delays and eight assumptions per delay. The detector, fit and first release are held fixed. Only the interpretation of the vector changes.

When the feed became 200 ms older, exact information about this change raised the number of timely measurements within 5 m from **8,570 to 14,244**. Of the paired outcomes, 6,413 gained credit and 739 lost credit. A wrong assumption can cost just as much. Applying the same adjustment to synchronized measurements dropped the count from 14,249 to 8,625.

| Simulated increase | Assumed increase | Timely within 5 m | Rate | Gained | Lost |
|---:|---:|---:|---:|---:|---:|
| 0 ms | 0 ms | 14,249 | 58.2% | 0 | 0 |
| 0 ms | 200 ms | 8,625 | 35.2% | 808 | 6,432 |
| 200 ms | 0 ms | 8,570 | 35.0% | 0 | 0 |
| 200 ms | 100 ms | 11,871 | 48.5% | 3,553 | 252 |
| 200 ms | 150 ms | 13,610 | 55.6% | 5,492 | 452 |
| 200 ms | 175 ms | 14,086 | 57.5% | 6,099 | 583 |
| 200 ms | 200 ms | 14,244 | 58.2% | 6,413 | 739 |
| 200 ms | 225 ms | 14,129 | 57.7% | 6,472 | 913 |
| 200 ms | 250 ms | 13,704 | 56.0% | 6,262 | 1,128 |
| 200 ms | 300 ms | 11,945 | 48.8% | 4,920 | 1,545 |

Success requires a clean matched control and prehistory, first response within two seconds, correct direction and transverse error at most 5 m. Gains and losses compare to assuming no change. At a true 200 ms increase all rows share the same 20,868 raw first indications. The number of timely correct directions was 20,671 across the tested assumptions. A large improvement in precision can occur without resolving any additional event.

## Consequences for a camera test

The [paired interval analysis](AGE_BUDGET.md) checks whether the **same** estimate would pass at every correction within ±25 ms. The single-offset comparisons below understate how many individual estimates can fail somewhere in that interval.

For this particular simulation, being off by 25 ms cost at most 0.8 percentage points in the pooled comparisons. At 100 ms the loss was roughly ten points. This makes **25 ms a useful experimental target** for checking relative clock changes. It is not a validated field tolerance. Record camera exposure times, report state times, clock adjustments and packet receipt times separately. A fixed display or buffering delay does not imply a shift in the underlying measurement timestamps.

Under nominal errors, giving the correct timing change yielded 2,530 of 2,720 timely accurate estimates in the delayed condition. Under an independent replacement of the 6 m noise process it yielded only 615 of 2,720. Timing information cannot recover a replaced noise history or displacement directly along the line of sight. No simulator clock label is available to a live receiver. Do not pick the correction that makes the residual look smallest.

Run `python -m airwatch.lag_report` to audit the data and `python -m airwatch.lag_figure Results/LagPlot.png` to reproduce the plot at a new path.
