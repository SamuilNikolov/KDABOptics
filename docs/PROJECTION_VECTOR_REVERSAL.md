# Can the same observations resolve a shift to either side?

In the same **3,445 complete simulated encounters**, the fit gave the correct lateral sign for both a 25 m rightward shift and a separate 25 m leftward shift in **32.95% at 6 s, 66.39% at 10 s and 90.13% at 14 s**. Each displaced stream had already warned at 6 s. The later fits used additional observations. From 6 to 14 s, 2,071 encounters gained the correct sign under both shifts and 101 lost it.

[Exploratory plan](PROJECTION_VECTOR_REVERSAL_PLAN.md) · [Aggregate frequencies](metrics/projection_vector_reversal.csv) · [Public calculation](../airwatch/projection_vector_reversal.py) · [Archive calculation](../airwatch/projection_vector_reversal_study.py)

## What a reversal tests

A large lateral error in the original fit can give the correct sign for one imposed shift even if the estimate would still point to the same side after reversing the shift. We made separate copies of the original reports with shifts of $+25u$ and $-25u$ meters, where $u$ points to the aircraft's right. Only the evaluator used the direction of the imposed shift and the original reports. The fit used the selected image bearings and the reports in its own stream.

For a fixed set of measurements and a rank-two design, write $e=u^\mathsf{T}\hat d_0$ for the unshifted estimate across the course. The two fitted components are $e+25$ and $e-25$. They have the desired signs if and only if $-25<e<25$. If $e=25$ the rightward sign is correct and the leftward component is zero. At $e=-25$ only the leftward sign is correct.

The same calculation across the mean camera bearing uses its unit normal $n$ and a half width of $25|n^\mathsf{T}u|$. All observed lateral shifts had a nonzero projection. This [second scoring direction](PROJECTION_VECTOR_AXES.md) measures the component across the line of sight. A forward shift can also have such a component.

## At the first warning

Of 5,280 replays, 1,441 lacked a usable window. Both displaced streams warned in the other 3,839. Their first warnings coincided within each replay, at 6 s in 3,768 and at 10 s in 71. Each fit used all valid pairs through its own first warning, including earlier isolated pairs. We retained the original Guarded tracks, timing correction, threshold, simulated errors and packet losses.

The earlier totals imply $2401+2707-3839=1269$ replays with both signs correct across the course because at least one sign must be correct. Direct fits of both copies verified this count. The corresponding count across the mean bearing was 3,743. The fractions were 33.06% and 97.50% among replays with warnings, or 24.03% and 70.89% of the full schedule.

## Changes over time

The first two rows use all first warnings and give the scoring axis. The other rows use the component across the course at the indicated time in seconds. Complete encounters had a usable decision in each of the three windows. Quiet and Warned partition those encounters by whether the unshifted copy ever warned. That restriction uses later information. Another 128 unshifted warnings arose in partial encounters, giving 602 overall.

Both, Right only and Left only count the shifts for which the estimated sign was correct. Gains and losses compare **both signs correct** with the same encounter at 6 s. Unavailable denotes rank loss at the specified time.

| Sample | Axis or time | Replays | Both | Right only | Left only | Unavailable | Gains | Losses |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| All | Bearing | 3,839 | 3,743 | 96 | 0 | 0 | — | — |
| All | Course | 3,839 | 1,269 | 1,132 | 1,438 | 0 | — | — |
| Complete | 6 | 3,445 | 1,135 | 1,065 | 1,245 | 0 | — | — |
| Complete | 10 | 3,445 | 2,287 | 634 | 524 | 0 | 1,525 | 373 |
| Complete | 14 | 3,445 | 3,105 | 154 | 186 | 0 | 2,071 | 101 |
| Quiet | 6 | 2,971 | 982 | 905 | 1,084 | 0 | — | — |
| Quiet | 10 | 2,971 | 1,982 | 540 | 449 | 0 | 1,312 | 312 |
| Quiet | 14 | 2,971 | 2,680 | 129 | 162 | 0 | 1,784 | 86 |
| Warned | 6 | 474 | 153 | 160 | 161 | 0 | — | — |
| Warned | 10 | 474 | 305 | 94 | 75 | 0 | 213 | 61 |
| Warned | 14 | 474 | 425 | 25 | 24 | 0 | 287 | 15 |

Among the 2,971 complete quiet controls, both signs were correct in 33.05% at the first warning and 90.21% at 14 s. Restricting the sample to quiet controls increased these rates by 0.11 and 0.07 percentage points, respectively, using unrounded counts. This comparison is retrospective. A monitor cannot see the alternative copies of a live report.

## Variation among the nine passages

The aggregate increase from 6 to 14 s was 57.18 percentage points. All nine development passages had positive changes. Giving each passage equal weight gave 58.89 points. Omitting one passage at a time gave 56.05 to 60.21 points. The ranges measure sensitivity to the observed passages. Shared trajectories, exposures and repeated report histories preclude treating the 3,445 encounters as independent flights.

| Passage | Complete | Both at 6 s | Both at 10 s | Both at 14 s | Gains | Losses | Change (points) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 92 | 30 | 52 | 89 | 59 | 0 | +64.13 |
| 2 | 94 | 35 | 64 | 87 | 53 | 1 | +55.32 |
| 3 | 267 | 83 | 184 | 240 | 163 | 6 | +58.80 |
| 4 | 279 | 65 | 193 | 258 | 199 | 6 | +69.18 |
| 5 | 279 | 92 | 223 | 261 | 172 | 3 | +60.57 |
| 6 | 279 | 67 | 138 | 222 | 173 | 18 | +55.56 |
| 7 | 356 | 129 | 280 | 333 | 209 | 5 | +57.30 |
| 8 | 890 | 307 | 602 | 845 | 557 | 19 | +60.45 |
| 9 | 909 | 327 | 551 | 770 | 486 | 43 | +48.73 |

The difference between two cutoffs includes changes in the number of reports, the spread of measured bearings and the optical errors. In particular, 101 encounters that resolved both signs at 6 s no longer did at 14 s. These results concern the direction of a fitted component. They do not measure error in the full vector, establish the cause of the discrepancy or justify delaying a warning.

## Verification

The public file gives anonymous frequencies. Row follows the [earlier passage order](metrics/projection_vector_ellipse_groups.csv). Coverage is full, partial or empty. The control flag records any unshifted warning. First gives the shared warning time, or unusable. Normal gives the first result across the bearing. Course records the results at 6, 10 and 14 s for full encounters and only the first result for partial encounters. B means both signs correct, R right only, L left only and U unavailable. A dash denotes no decision.

~~~text
python -B -S -m airwatch.projection_vector_reversal
python -B -S -m unittest airwatch.test_projection_vector_reversal
~~~

The checks reconcile [first signs on both axes](PROJECTION_VECTOR_AXES.md), [rightward outcomes by coverage and time](PROJECTION_VECTOR_SCHEDULE.md), [three successive rightward signs on quiet controls](PROJECTION_VECTOR_FIRST.md) and [both final signs](PROJECTION_VECTOR_SIGN.md). The archive replay also checks times and masks within each replay and compares both direct fits with the translated control fit. A separate QR solution of the unshifted bearing equations reproduced all 247 frequencies from 10,729 fitted time points. To repeat the direct calculation with NumPy and the four local archives, run

~~~text
python -B -m unittest airwatch.test_projection_vector_reversal_study
python -B -m airwatch.projection_vector_reversal_study PATH_TO_ARCHIVES
~~~
