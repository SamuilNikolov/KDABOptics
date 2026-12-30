# How strongly do the original image warnings depend on report correlation?

**Changing the correlation of successive simulated position errors moved the unshifted warning fraction from 2.73% to 10.40% on the same 11,102 usable windows.** All three cases used the same marginal error scales. A larger number of new forward warnings accompanied the larger number of unshifted warnings.

[Plan](PROJECTION_CORRELATION_PLAN.md) · [Results](metrics/projection_correlation.csv) · [Calculation](../airwatch/projection_correlation.py) · [Replay](../airwatch/projection_correlation_study.py) · [Tests](../airwatch/test_projection_correlation.py)

## What varied?

The [ellipse study](PROJECTION_VECTOR_COVARIANCE.md) changed the assumed uncertainty of a fixed estimate. Here we changed the report coordinates and repeated the [primary image comparison](REPORT_PROJECTION.md) with its original threshold of five. We held the independent optical selections, measurement epochs, clock estimates, packet losses, flight paths and camera settings fixed.

For each of east, north and up, let $u_t$ denote a Gaussian draw with standard deviation 3, 3 or 5 m, respectively. We set $e_1=u_1$ and

$$
e_t=\rho e_{t-1}+\sqrt{1-\rho^2}\,u_t .
$$

We used the same initial value and innovations in all models and advanced the recurrence at every scheduled second, even when a packet was lost. The marginal variance remains unchanged in the model. The observed sample variances need not agree exactly. The original lag-one correlation was $0.9^5=0.59049$. The alternatives were independent errors and a stress case at 0.9. None of these correlations was estimated from an aircraft.

For four consecutive reports with the same component variance $\sigma^2$, the variance of their mean is $\sigma^2(4+6\rho+4\rho^2+2\rho^3)/16$. Its standard deviation is 0.50, 0.76 or 0.94 times the single-report standard deviation for the three correlations in increasing order. The actual image comparison also involves projection, motion, optical errors and missing packets. We recalculated it directly.

## Guarded with shared timing

No packet mask changed among the three models or the four 25 m displacements. Each model retained 11,102 windows out of 15,840. Of 5,280 encounter replays, 3,445 were complete, 394 partial and 1,441 empty. Each complete replay contributed three disjoint windows. The [encounter endpoint](PROJECTION_ENCOUNTER.md) counts a replay once if any window warns.

| Lag-one correlation | Unshifted windows warned | Complete controls warned | New at 25 m ahead | New at 25 m behind | New at 25 m right |
|---|---:|---:|---:|---:|---:|
| 0 | 303 (2.73%) | 116 (3.37%) | 750 | 556 | 10,799 |
| 0.59049 | 756 (6.81%) | 474 (13.76%) | 920 | 809 | 10,346 |
| 0.9 | 1,155 (10.40%) | 623 (18.08%) | 1,030 | 853 | 9,947 |

At zero correlation, 19 control windows gained a warning and 472 lost one relative to the original simulation. All nine passages had fewer unshifted warnings. At 0.9, 590 gained and 191 lost a warning. Eight passages had more unshifted warnings and one had fewer.

## Comparing the same quiet controls

A new warning requires a quiet control under that error model. Of the 11,102 usable windows, **9,737 were quiet under all three models**. The following counts are restricted to those windows, thereby holding the comparison set fixed.

| Lag-one correlation | 25 m ahead | 25 m behind | 25 m right | 25 m left |
|---|---:|---:|---:|---:|
| 0 | 459 (4.71%) | 317 | 9,737 | 9,737 |
| 0.59049 | 702 (7.21%) | 585 | 9,737 | 9,737 |
| 0.9 | 942 (9.67%) | 789 | 9,737 | 9,737 |

Every rightward shift warned on every usable window. Its change in new warnings in the first table arose entirely from the change in control status. The forward response varied even among windows with quiet controls throughout. Selection on all three controls is a simulation diagnostic. A field system would receive just one stream.

## Sensitivity to the repeated passages

The differences below use the original correlation as baseline. Each passage contributes its paired change per scheduled window, then each passage receives equal weight. The omission columns repeat that calculation after dropping one group. All entries are percentage points.

| Outcome | Correlation | Mean change | Omit one passage | Omit one aircraft seed |
|---|---:|---:|---:|---:|
| Unshifted warning | 0 | −3.22 | −3.60 to −2.66 | −4.01 to −2.31 |
| Unshifted warning | 0.9 | +3.10 | +2.53 to +3.55 | +2.25 to +4.02 |
| New warning at 25 m ahead | 0 | −1.18 | −1.41 to −0.97 | −1.35 to −0.79 |
| New warning at 25 m ahead | 0.9 | +0.65 | +0.45 to +0.96 | +0.45 to +1.07 |

A change in warning count at a fixed threshold cannot establish improved discrimination when the control rate also changes. These comparisons share nine simulated passages. They do not measure error correlation, warning probability or response in the field.

## Reproduction

```powershell
python -B -m unittest airwatch.test_projection_correlation
python -B -m airwatch.projection_correlation_study Results/anchors.sqlite Results/report-projection.sqlite Results/pixel-clock.sqlite Results/correlation.sqlite Results/projection_correlation.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The replay checks three original private archives and requires fresh output names. It retains the error draws and sequences, packet masks and signed residuals with links to the original observations. The `event` field counts a warning on a control row and a new warning on a displaced row. Gains and losses compare this event with the original error model. The `both_quiet` and `quiet_` fields compare two models at a time. The `all_quiet` fields restrict the comparison to all three. History transitions count any raw warning on fully matched replays. Blank or missing observations receive no credit.

Independent verification used the seeded draws, a triangular transformation for each correlation, direct trajectory interpolation, pinhole projection and the original selected exposure slots. It reproduced 1,900,800 masks, residual vectors and decisions including missing outcomes, and all 5,640 entries of the 120 aggregate rows. The largest absolute difference in scaled residual components was below one billionth.
