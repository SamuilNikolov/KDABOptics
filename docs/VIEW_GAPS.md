# Missing image measurements and the choice of viewpoint

A 25 m forward displacement triggered more new warnings in the oblique view even when each block of four requests could lose one image measurement. With a one-unit limit on image error, the difference was at least **921 of 2,880** scheduled windows under nominal timing. With 100 ms of added report age the lower limit fell to **597 of 2,880**. These differences correspond to 31.98 and 20.73 percentage points, respectively, rounded to two decimals.

The comparison uses [analytical projections](VIEW_GEOMETRY.md) on ten paths. It assumes correct association and a measurement at the requested time whenever that observation is present. It gives no probability that a camera will meet either condition. The [rendered comparison](VIEW_PANEL_STATUS.md) and field measurements remain pending.

[Analysis plan](VIEW_GAPS_PLAN.md) · [Path counts](metrics/view_gaps.csv) · [No-gap comparison](VIEW_LOCALIZATION.md)

## Why the time of a gap matters

The same image enters 96 simulated report histories. If the aircraft cannot be measured at one request, it is missing from every history at that time. The 1 Hz packet losses can differ between histories. A missing image has no additional effect on a history that already lost the corresponding packet.

A gap can introduce a warning. For example, take four collinear shifted residuals of 0, 6, 6 and 6 scaled units with a zero control residual. Their mean is 4.5, below the threshold of five. Losing the first observation raises the mean to six. Conversely, for 8, 4, 4 and 4, the original mean is five and losing the first observation clears the warning. If only two pairs were present, losing either prevents a decision.

Each path has three disjoint blocks of four image requests 500 ms before the corresponding scheduled receipts. At a missing request there is no measurement within the matching tolerance. This may require a gap spanning several frames. We enumerated every allowed set of missing times in each block. With up to one omission there are five choices, including no gap. With up to two there are eleven.

We used the same observations for the original reports and their displaced copies. For each mask we counted the outcomes across all 96 histories **before** choosing the smallest and largest counts. The two sites can have different gaps. Neither the threshold nor the age correction changes.

## Window counts

* **Age** gives additional unobserved report age in milliseconds. **B** bounds the norm of the error in the mean image point after scaling by $1000/f$. One unit is about 4.41 pixels. The two report streams share that [image error](VIEW_LOCALIZATION_PLAN.md).
* **Gaps** gives the maximum missing requests in each block. **Usable** gives the limits for either site. Each window needs at least two pairs. Unavailable windows remain in the denominator of 2,880 and contribute no warnings.
* **Control** counts unshifted warnings. **New** counts displaced warnings on controls that were usable and quiet on the same reports. Each entry gives lower and upper limits, or a single value when they coincide.
* **Low** and **high** bound the difference in new warnings, oblique minus near, in percentage points of scheduled windows. The lower limit subtracts the near upper count from the oblique lower count. The upper limit reverses the endpoints. **Paths** counts strictly positive lower limits out of ten.

| Age | B | Gaps | Usable | Near control | Near new | Oblique control | Oblique new | Low | High | Paths |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 0 | 2,843 | 82 | 163 | 88 | 2,214 | 71.22 | 71.22 | 10 |
| 0 | 0 | 1 | 2,634 to 2,843 | 73 to 132 | 123 to 215 | 74 to 134 | 1,989 to 2,250 | 61.60 | 73.85 | 10 |
| 0 | 0 | 2 | 1,957 to 2,843 | 55 to 166 | 86 to 220 | 54 to 169 | 1,417 to 2,250 | 41.56 | 75.14 | 10 |
| 0 | 1 | 0 | 2,843 | 31 to 234 | 16 to 486 | 27 to 239 | 1,664 to 2,653 | 40.90 | 91.56 | 10 |
| 0 | 1 | 1 | 2,634 to 2,843 | 24 to 292 | 7 to 544 | 22 to 302 | 1,465 to 2,660 | 31.98 | 92.12 | 10 |
| 0 | 1 | 2 | 1,957 to 2,843 | 17 to 322 | 3 to 553 | 15 to 329 | 1,032 to 2,660 | 16.63 | 92.26 | 9 |
| 100 | 0 | 0 | 2,843 | 89 | 129 | 133 | 1,622 | 51.84 | 51.84 | 10 |
| 100 | 0 | 1 | 2,634 to 2,843 | 79 to 136 | 102 to 166 | 100 to 194 | 1,442 to 1,649 | 44.31 | 53.72 | 10 |
| 100 | 0 | 2 | 1,957 to 2,843 | 58 to 166 | 64 to 174 | 84 to 215 | 1,027 to 1,659 | 29.62 | 55.38 | 10 |
| 100 | 1 | 0 | 2,843 | 27 to 235 | 9 to 390 | 42 to 353 | 1,221 to 2,060 | 28.85 | 71.22 | 7 |
| 100 | 1 | 1 | 2,634 to 2,843 | 21 to 305 | 3 to 461 | 36 to 445 | 1,058 to 2,098 | 20.73 | 72.74 | 7 |
| 100 | 1 | 2 | 1,957 to 2,843 | 17 to 332 | 1 to 468 | 25 to 469 | 739 to 2,098 | 9.41 | 72.81 | 5 |

With at most one missing request and $B=1$, the nominal lower limit comes from 1,465 oblique warnings minus 544 near the axis. The added age reduces these endpoints to 1,058 and 461. Every path retained a positive lower limit at nominal timing and seven did with the extra age. In the latter condition the oblique control count lies between 36 and 445. A larger response to the shift alone does not establish an acceptable unshifted warning rate.

With two missing requests allowed, the lower limit under added age and $B=1$ was still positive in aggregate (271 windows), but only five paths individually retained that guarantee. A nonpositive lower limit on a path does not establish that the ordering reversed.

## Dependence on the chosen paths

Each cell gives the range of one endpoint in percentage points after withholding a complete path (2,592 scheduled windows remaining) or both paths assigned to an aircraft type (2,304 remaining). The paired paths have different motions. No detector, aircraft appearance or predicted type enters the calculation.

| Age | B | Gaps | Omit path, low | Omit path, high | Omit type, low | Omit type, high |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 0 | 68.71 to 74.00 | 68.71 to 74.00 | 66.54 to 76.09 | 66.54 to 76.09 |
| 0 | 0 | 1 | 59.38 to 63.97 | 71.53 to 76.66 | 57.20 to 65.71 | 69.40 to 78.73 |
| 0 | 0 | 2 | 40.05 to 43.09 | 72.96 to 78.09 | 38.24 to 44.01 | 70.66 to 80.34 |
| 0 | 1 | 0 | 37.38 to 43.75 | 90.82 to 92.82 | 34.29 to 46.88 | 89.97 to 93.71 |
| 0 | 1 | 1 | 29.01 to 34.38 | 91.44 to 93.44 | 26.48 to 36.68 | 90.62 to 94.36 |
| 0 | 1 | 2 | 14.43 to 18.83 | 91.55 to 93.60 | 12.72 to 19.79 | 90.76 to 94.53 |
| 100 | 0 | 0 | 47.88 to 56.94 | 47.88 to 56.94 | 43.45 to 63.19 | 43.45 to 63.19 |
| 100 | 0 | 1 | 40.62 to 48.69 | 49.92 to 58.80 | 36.46 to 54.12 | 45.53 to 64.97 |
| 100 | 0 | 2 | 26.97 to 32.52 | 51.50 to 60.57 | 23.74 to 36.07 | 47.05 to 66.84 |
| 100 | 1 | 0 | 25.42 to 32.06 | 68.29 to 75.73 | 21.40 to 36.07 | 64.71 to 80.82 |
| 100 | 1 | 1 | 17.86 to 23.11 | 69.91 to 77.08 | 14.97 to 26.04 | 66.54 to 81.81 |
| 100 | 1 | 2 | 7.29 to 10.73 | 69.98 to 77.16 | 5.21 to 12.02 | 66.62 to 81.90 |

For exact image points, each separate endpoint is attainable in this model. The three blocks use disjoint images and each site can have its own missing times. A single pattern need not yield all endpoints at once. With $B=1$, the same image may require incompatible errors in different histories to reach the individual extremes. Their sums are therefore outer bounds. Neither the bounds nor the omission ranges are confidence intervals for future flights.

## Reproduction

The [aggregate calculation](../airwatch/view_gaps.py) reads 240 rows, verifies the complete-image limits against the previous study and reconstructs both tables. These commands use the Python standard library.

    python -B -S -m airwatch.view_gaps
    python -B -S -m unittest airwatch.test_view_gaps

The [numerical replay](../airwatch/view_gaps_study.py) needs NumPy. It rescores each extremizing pattern at zero image error. An [independent check](../airwatch/test_view_gaps_study.py) selects the contributing reports directly, recomputes their signed means and checks the bounded decisions using an angular construction.

    python -B -m airwatch.view_gaps_study
    python -B -m unittest airwatch.test_view_gaps_study airwatch.test_view_localization_study

With zero through four delivered packets the original counts were 1, 36, 292, 1,050 and 1,501 windows, respectively. Of the eleven masks, 4 retain at least two pairs for a window with two packets, 8 with three packets and all 11 with four. Across two sites and two ages this gives 104,316 supported comparisons among 126,720 combinations. They reuse observations and reports.
