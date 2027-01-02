# Can an independent reference establish that the camera improves on zero?

With exact simulated positions, the transverse measurement was closer than zero to the report discrepancy at **995 of 1,098 forward warnings**. If each reference position had a 1 m horizontal error bound, **591** of those comparisons would favor the measurement for every admissible placement of the reference centers. All 1,002 measurements originally within 5 m would still meet that tolerance. The 5 m criterion and the comparison with zero answer different questions.

[Analysis plan](PROJECTION_REFERENCE_PRECISION_PLAN.md) · [Passage counts](metrics/projection_reference_precision.csv) · [Calculation](../airwatch/projection_reference_precision.py) · [Checks](../airwatch/test_projection_reference_precision.py) · [Archive replay](../airwatch/projection_normal_reference_study.py)

## What changes in this comparison?

Only the information available to the evaluator changes. The 55 recordings, tracks selected from images, shared age correction and first warnings are fixed. The 96 histories of 1 Hz reports for each of nine simulated development passages recur across recordings. All four streams retained their original observations through the first warning, including earlier isolated pairs. We kept warnings that also occurred on the [unshifted reports](PROJECTION_NORMAL_CONTROL.md).

The target is the [signed component of the report discrepancy](PROJECTION_NORMAL_REFERENCE.md) across the mean camera bearing, including original position error. At 25 m forward the median absolute projection of the imposed shift alone was only 3.79 m. A 5 m tolerance can therefore be relatively easy to meet. The comparison with a constant estimate of zero uses the same uncertain target for both estimates.

Each stream has 5,280 scheduled replays. In each, 1,441 lacked a usable window. A quiet replay had a usable window but no warning. Every first warning gave a defined transverse measurement.

| Stream | Quiet | Warnings | Within 5 m | Measurement closer | Zero closer | Both criteria |
|---|---:|---:|---:|---:|---:|---:|
| Control | 3,237 | 602 | 506 | 425 | 177 | 425 |
| Forward | 2,741 | 1,098 | 1,002 | 995 | 103 | 995 |
| Right | 0 | 3,839 | 3,743 | 3,743 | 96 | 3,743 |
| Left | 0 | 3,839 | 3,743 | 3,743 | 96 | 3,743 |

These are the results with exact simulated reference positions. Both criteria means that the estimate was within 5 m and strictly closer than zero. An unshifted warning may meet both criteria because the original reports already contain position error. This does not justify the warning as evidence of an added shift.

## A hypothetical 1 m reference radius

Let $q$ be the length of the sum of the unit bearings divided by their number. Each reference disk has radius $r$, including timing and registration uncertainty. The resulting error interval has half width $r/q$. Consider two calculations.

* **Centered.** Place the center of each disk on the true position at the report epoch. This gives the interval a reviewer would see if the centers happened to be exact.
* **All centers.** Require the conclusion for every center within $r$ of the true position. Accounting for both center displacement and interval width gives a half width of $2r/q$ about the simulated error. This is a sensitivity calculation before observing any centers. A [field review](ROOFTOP_DISTANCE.md#review-against-independent-positions) uses the actual centers and the single bound $r/q$.

At $r=1$ m both calculations preserve every classification against 5 m, including the same 96 errors over 25 m from one recording. The ranking is less stable. The table gives the number of strict wins for each estimate and the number for which the comparison is unresolved. The last three columns use the joint criterion. The range omits one whole passage at a time from the scheduled fraction.

| Stream | Centers | Measured | Zero | Unresolved | Both | Per warning (%) | Per replay (%) | Omission range (%) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Control | Centered | 159 | 96 | 347 | 159 | 26.41 | 3.01 | 2.21–3.63 |
| Control | All | 36 | 96 | 470 | 36 | 5.98 | 0.68 | 0.48–0.83 |
| Forward | Centered | 905 | 96 | 97 | 905 | 82.42 | 17.14 | 14.02–20.90 |
| Forward | All | 591 | 96 | 411 | 591 | 53.83 | 11.19 | 8.90–13.68 |
| Right | Centered | 3,743 | 95 | 1 | 3,743 | 97.50 | 70.89 | 64.42–75.98 |
| Right | All | 3,743 | 95 | 1 | 3,743 | 97.50 | 70.89 | 64.42–75.98 |
| Left | Centered | 3,743 | 96 | 0 | 3,743 | 97.50 | 70.89 | 64.42–75.98 |
| Left | All | 3,743 | 96 | 0 | 3,743 | 97.50 | 70.89 | 64.42–75.98 |

Of the 411 unresolved forward comparisons under all centers, 404 originally favored the measurement and seven favored zero. An unresolved comparison is not a reversal. At an individual warning, some allowed center could produce an interval admitting a tie or both orderings. A single physical reference trajectory need not realize all such cases together.

The two lateral shifts used identical observations. Their estimation errors relative to the report target agree, but the report targets include both the shift and the original noise. Reversing the shift does not reverse that noise. The advantage over zero can therefore differ.

## Dependence on radius

Each cell gives the number of first warnings meeting **both** criteria for every allowed center. The common radius applies to all positions in a warning. The calculations assume simultaneous bounds. No probability distribution or degree of independence is assigned to the reference errors.

| Radius (m) | Control | Forward | Right | Left |
|---:|---:|---:|---:|---:|
| 0 | 425 | 995 | 3,743 | 3,743 |
| 0.5 | 159 | 905 | 3,743 | 3,743 |
| 1 | 36 | 591 | 3,743 | 3,743 |
| 1.5 | 15 | 202 | 3,719 | 3,719 |
| 2 | 3 | 49 | 3,309 | 3,309 |
| 2.5 | 0 | 0 | 0 | 0 |
| 5 | 0 | 0 | 0 | 0 |

At 2 m, 974 forward measurements still met the tolerance for all centers. Fifty were closer than zero and 49 met both conditions. At 2.5 m, $2r/q\geq5$ m because $q\leq1$. Only exact zero error with perfectly parallel bearings could still certify the 5 m criterion at this radius. None of the warnings met that condition.

The radii are design scenarios. They do not describe the precision of a phone, a navigation receiver or a future reference instrument. The calculations say nothing about error along the line of sight or the cause of a disagreement. Repeated histories do not add independent trajectories.

## Reproduction

    python -B -S -m airwatch.projection_reference_precision
    python -B -S -m unittest airwatch.test_projection_reference_precision

The 360 aggregate rows follow the anonymous order of the [nine passages](metrics/projection_vector_ellipse_groups.csv). Each stream and passage has ten distinct effective budgets. The budget in centimeters equals the radius in centimeters for Centered and twice the radius for All. Equal budgets share one row. The columns within, outside and tol_open partition warnings by the closed 5 m test. The next four columns partition them by the strict comparison with zero, including exact ties and unresolved rankings. The final column counts the intersection of within and measured.

The public checks reconcile the exact reference with the [original frequencies](metrics/projection_normal_reference.csv), verify nested decisions and reproduce the tables above. The original signed bins alone cannot determine what happens at a nonzero radius. Reconstructing those cells uses the [same six archives](PROJECTION_NORMAL_REFERENCE.md#reproduction).

    python -B -m unittest airwatch.test_projection_normal_reference_study
    python -B -m airwatch.projection_normal_reference_study PATH_TO_ARCHIVES

The replay checks each previously published table and the new precision counts. An independent calculation reconstructed the bearings as angles and the simulated positions from the unshifted reports less their stored noise. It moved the reference centers along both signed normals, widened each interval once, and compared the absolute errors at its endpoints. All 360 aggregate rows agreed. At every endpoint the two absolute errors differed by more than $6\times10^{-6}$ m, as did the measurement's absolute error and the 5 m tolerance. This gap describes numerical separation in the simulation.
