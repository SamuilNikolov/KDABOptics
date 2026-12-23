# Runway geometry can recover depth and can also manufacture disagreement

[Measurement design](RUNWAY_BOUNDS.md) · [Static analytical table](metrics/runway_stress_910/summary.csv)

## Before using a runway constraint

The strongest result in this exercise is a failure case. Suppose the optical estimator treats 10 m either side of the runway centerline as a firm limit. The actual aircraft is 25 m to the side and its position is reported **exactly**. Under the 12 m and ±250 ms allowances the estimator still excluded zero range error in **990 of 1,170** examples along 07L and **1,108 of 1,170** along 07R. The estimator cannot tell when its own runway assumption fails. At 45 m off the 07L line, 630 of 2,340 simulated ±150 m displacements even received the opposite sign.

For an aircraft exactly above the centerline, constraints can help with shifts that have no angular signature. Each entry below gives correct signed results out of 1,170 tests, followed by the median full width of the range discrepancy interval. There were no reversed signs on these centerline examples. The report comparison includes 12 m position uncertainty and ±250 ms at up to 90 m/s. An interval can correctly recover the sign and still be too wide for precise localization.

| Assumed half width | 07L, signed / median width | 07R, signed / median width |
|---|---:|---:|
| 3 m | 1,026 / 168 m | 1,170 / 120 m |
| 10 m | 756 / 265 m | 1,170 / 187 m |
| 25 m | 303 / 471 m | 481 / 322 m |
| 45 m | 109 / 747 m | 120 / 490 m |

This grid uses the rounded synthetic optical center in local ENU (1416.29, 413.61, 17.81) m. There are 39 stations from 2.5% through 97.5% of each length, three local heights (0, 25, 100 m) and five azimuth errors between −0.12° and +0.12° in steps of 0.06°. Each centerline result therefore uses 585 points. Nonzero cross-track offsets are tested on both sides. Shifted points are tested at both ±150 m along the true ray. All applied report noise and time offsets are zero. Only the comparison margins allow for these errors. No detector, temporal persistence, second aircraft or real imagery is involved.

The table includes missing solutions in its scheduled denominators. Widths are conditional on a finite result. The listed incorrect indications for unchanged reports are single measurements. The full grid reproduced with `python -m airwatch.runway_stress` checks containment of every example meeting the stated conditions. The closest practical question for a field pilot is whether a separate optical source can establish the runway and lateral limit accurately enough. Until then keep this diagnostic separate from the general detector.
