# Can a first warning resolve the sign of a displacement?

A 25 m rightward shift illustrates the difference between detecting a discrepancy and estimating its direction. **All 3,839 first-warning ellipses excluded the origin. Yet 3,630 spanned zero along the direction of the shift.** An elongated ellipse can miss the origin while crossing the line of zero rightward displacement elsewhere. Under the assumed report covariance, only 110 projected intervals lay wholly above zero and 99 lay wholly below it.

[Analysis plan](PROJECTION_VECTOR_ELLIPSE_PLAN.md) · [Decision counts](metrics/projection_vector_ellipse.csv) · [Passage totals](metrics/projection_vector_ellipse_groups.csv) · [Public calculation](../airwatch/projection_vector_ellipse.py) · [Archive calculation](../airwatch/projection_vector_ellipse_study.py)

## What was measured

We reused the [full schedule](PROJECTION_VECTOR_SCHEDULE.md) of 55 recordings from nine simulated development passages, each recording paired with 96 report histories. In each replay Guarded selected a track from images alone. We retained its abstentions. In each stream we stopped at the first four-receipt window with at least two valid pairs and a scaled norm of at least five. The possible cutoffs were 6, 10 and 14 s. The fit used every valid pair through that cutoff, including isolated pairs in earlier windows.

Each stream had 5,280 scheduled replays. In 1,441 there was no usable window. A further 3,237 unshifted, 2,741 forward and zero rightward replays had a usable window without any warning. Every first warning admitted a rank-two fit. Each shifted population includes replays whose controls warned. The forward and rightward warnings can involve different recordings, histories and cutoffs.

We propagated the [simulated report covariance](PROJECTION_VECTOR_COVARIANCE.md) through the ordinary least squares estimate. The model uses a 3 m standard deviation per horizontal coordinate and a correlation of 0.59049 per second, preserving gaps. We used the nominal 95% ellipse for a single fixed cutoff. Its projection onto the known direction of the injected displacement gives a closed interval. We used the injection only for evaluation. An interval touching zero counts as containing zero.

## Point estimates and projected intervals

The two percentage columns for each shift divide by all 5,280 scheduled replays and by that shift's warnings. Only the three interval rows partition the warnings.

| Event at first warning | Forward | Scheduled (%) | Warned (%) | Rightward | Scheduled (%) | Warned (%) |
|---|---:|---:|---:|---:|---:|---:|
| Positive point estimate | 691 | 13.09 | 62.93 | 2,401 | 45.47 | 62.54 |
| Interval above zero | 20 | 0.38 | 1.82 | 110 | 2.08 | 2.87 |
| Interval below zero | 102 | 1.93 | 9.29 | 99 | 1.88 | 2.58 |
| Interval contains zero | 976 | 18.48 | 88.89 | 3,630 | 68.75 | 94.56 |
| Ellipse excludes the origin | 767 | 14.53 | 69.85 | 3,839 | 72.71 | 100.00 |
| Ellipse excludes the applied vector | 185 | 3.50 | 16.85 | 319 | 6.04 | 8.31 |

Even a strictly positive projection could accompany a large error in another component or in the magnitude. Of the 20 forward and 110 rightward ellipses with a strictly positive projection, only 4 and 42, respectively, contained the applied vector. This overlap was calculated after inspecting the planned margins.

The control had 602 warnings. In 152 the ellipse excluded zero displacement, representing **2.88% of all scheduled controls and 25.25% of controls with warnings**. The first fraction requires both a warning and exclusion of zero. The second conditions on a decision made with the same observations. Neither measures the unconditional coverage of a fixed-time estimator. The [191 exclusions in 3,445 complete controls](PROJECTION_VECTOR_COVARIANCE.md) used the final cutoff and a different population.

## Dependence on a single passage

Entries give counts divided by warnings for the indicated stream. The control column counts ellipses excluding zero. The other columns count projected intervals. Rows follow the [published passage order](metrics/projection_vector_schedule_groups.csv).

| Scheduled | Control | Forward above | Forward below | Rightward above | Rightward below |
|---:|---:|---:|---:|---:|---:|
| 480 | 8/55 | 3/88 | 1/88 | 4/96 | 0/96 |
| 480 | 96/99 | 0/99 | 96/99 | 1/192 | 96/192 |
| 480 | 15/120 | 9/223 | 0/223 | 15/288 | 0/288 |
| 480 | 9/97 | 0/238 | 5/238 | 9/288 | 2/288 |
| 480 | 8/76 | 3/160 | 0/160 | 6/288 | 0/288 |
| 480 | 6/68 | 5/144 | 0/144 | 12/288 | 0/288 |
| 480 | 4/13 | 0/38 | 0/38 | 3/479 | 1/479 |
| 960 | 6/68 | 0/98 | 0/98 | 10/960 | 0/960 |
| 960 | 0/6 | 0/10 | 0/10 | 50/960 | 0/960 |

One passage contributed 96 of the 102 negative forward intervals, 96 of the 99 negative rightward intervals and 96 of the 152 control exclusions. Omitting it left 6 of 999, 3 of 3,647 and 56 of 503, respectively. Equal totals within a passage do not establish that the same histories supplied the events. The direction of the comparison between positive and negative forward counts reverses on this omission.

All nine passages gave a higher fraction of strictly positive intervals for the rightward shift among warnings. The pooled difference was 1.04 percentage points, ranging from 0.25 to 1.47 on omitting one passage at a time. Per scheduled replay the difference was 1.70 points (0.93 to 1.85). The control exclusion fraction among warnings ranged from 11.13% to 28.42% on single omissions. Repeated histories reuse images and motion. These ranges describe sensitivity to the passages represented.

## Changing the boundary or the correlation

We held the fit and the warning time fixed. The wider ellipse uses a tail probability of 0.05/3 for each of the three possible cutoffs. The independent calculation sets the serial correlation to zero and retains the original boundary. Gains and losses compare the same warnings with the primary calculation. The last two columns count exclusions in two dimensions.

| Rule and shift | Above | Gained / lost | Below | Gained / lost | Contains zero | Origin out | Applied vector out |
|---|---:|---:|---:|---:|---:|---:|---:|
| Wider, forward | 3 | 0 / 17 | 97 | 0 / 5 | 998 | 607 | 141 |
| Wider, rightward | 45 | 0 / 65 | 96 | 0 / 3 | 3,698 | 3,839 | 176 |
| Independent, forward | 107 | 90 / 3 | 98 | 0 / 4 | 893 | 967 | 384 |
| Independent, rightward | 73 | 0 / 37 | 96 | 0 / 3 | 3,670 | 3,839 | 692 |

The wider boundary removed 26 control exclusions and added none, leaving 126. Assuming independence added 103 and removed five, leaving 250. Removing serial correlation can increase or decrease uncertainty in a particular linear combination of reports. The independent calculation reversed the ordering of the positive fractions among warnings. Its rightward minus forward difference was −7.84 points (−8.97 to −6.83 on single omissions). The wider boundary gave +0.90 points (+0.59 to +1.26).

The covariance describes report position errors alone. Timing, calibration, optical measurement and track association can all affect the fitted vector. The three-cutoff bound presumes a valid marginal error model at each scheduled decision time. It cannot confer 95% conditional coverage after selection. Neither a warning nor a signed interval identifies the cause of the disagreement.

## Reproduction

The first command reconstructs the comparisons from the public tables. The second checks the counts and text without any numerical packages.

~~~text
python -B -S -m airwatch.projection_vector_ellipse
python -B -S -m unittest airwatch.test_projection_vector_ellipse
~~~

Each decision row gives the stream, first cutoff or reason for no warning, point sign and three ellipse outcomes. The point sign is C for positive, I for nonpositive, U for unavailable and a dash when inapplicable. The letters P, N and Z mean strictly positive, strictly negative and containing zero. X denotes a control with no sign. Each letter is followed by two bits for excluding the origin and excluding the imposed vector, respectively. A dash denotes no ellipse. Passage rows extend the earlier schedule totals with control warnings and counts under all three rules.

With the four original simulation archives and NumPy, the following commands test the geometry and compare the reconstruction with both public files.

~~~text
python -B -m unittest airwatch.test_projection_vector_ellipse_study
python -B -m airwatch.projection_vector_ellipse_study PATH_TO_ARCHIVES
~~~

We checked scheduled times and report membership across streams. At each displaced warning the fitted center agreed within 0.000001 m per coordinate with the control estimate on that same prefix plus the applied vector. The squared standardized distances to the respective targets also agreed within numerical tolerance.

A separate calculation used the control distances and simulated course, rotated the normal equations into the frame of the first observation and propagated the original independent innovations. It reproduced all 125 decision cells and nine passage totals. The smallest absolute distances from the boundaries exceeded 0.0028 for squared distance to the origin, 0.00029 for squared distance to the target and 0.0010 for the standardized signed projection. This checks numerical agreement on the same simulated observations.
