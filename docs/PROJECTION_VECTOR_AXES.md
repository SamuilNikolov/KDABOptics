# Why did the lateral signs disagree?

**In 1,438 of 3,839 first warnings for a 25 m rightward shift, the same fitted displacement pointed to the correct side of the camera bearing and the wrong side of the aircraft course.** Adding earlier observations and fitting two components changed none of the signs across the bearing. The change came when we projected the fitted vector onto the direction perpendicular to the course.

[Exploratory plan](PROJECTION_VECTOR_AXES_PLAN.md) · [Joint frequencies](metrics/projection_vector_axes.csv) · [Public calculation](../airwatch/projection_vector_axes.py) · [Archive calculation](../airwatch/projection_vector_axes_study.py)

## Holding the observations fixed

We retained the original 55 recordings of nine simulated development passages and 96 report histories per recording. In separate replays of each history we displaced the reports by 25 m to the right or left. Each stream used the same Guarded track and timing correction. The optical selection had no access to the displacement or reported position.

Each shift produced a first warning in 3,839 of 5,280 replays. The other 1,441 lacked a usable window. Each shift first warned at 6 s in 3,768 replays and at 10 s in 71. Every warning gave a rank-two fit. Each comparison below uses one stream's first warning, even if its unshifted control also warned.

| Quantity scored at the first warning | Rightward correct | Leftward correct |
|---|---:|---:|
| Mean signed distance in the warning window | 3,839 | 3,743 |
| Mean signed distance through the warning | 3,839 | 3,743 |
| Fitted component across the mean camera bearing | 3,839 | 3,743 |
| Same fitted vector projected onto the imposed shift | 2,401 | 2,707 |

The first three rows agreed within every replay. The first uses only the warning window. The second includes any earlier valid pairs. The third uses those same pairs to fit a horizontal displacement and measures its component normal to the observed mean bearing. The last row scores the same vector along the imposed shift. No point estimate was exactly zero on either axis.

## Where the signs changed

Let $\mathbf b$ denote the normalized sum of observed horizontal bearings, $\mathbf n$ a perpendicular unit vector and $\mathbf u$ the known unit direction of the imposed shift. The fits used neither $\mathbf u$ nor the unshifted reports. The evaluator calculated

$$
\mathbf u^\mathsf{T}\hat{\mathbf d}
=(\mathbf u^\mathsf{T}\mathbf n)(\mathbf n^\mathsf{T}\hat{\mathbf d})
+(\mathbf u^\mathsf{T}\mathbf b)(\mathbf b^\mathsf{T}\hat{\mathbf d}).
$$

All selected windows showed approaching motion. The first term has the sign of the component across the bearing when oriented toward the imposed shift. Even a small angle between the two scoring axes can change the sign if the fitted component parallel to the bearing is sufficiently large and opposes the first term.

For rightward shifts the second term reversed 1,438 correct signs (37.46% of warnings) and corrected none. For leftward shifts it reversed 1,132 correct signs (29.49%) and corrected 96. Omitting one passage at a time gave reversal fractions of 34.84% to 41.13% for rightward shifts and 26.92% to 32.65% for leftward shifts. Each denominator includes every warning for that shift in the retained passages. These ranges describe sensitivity to the nine passages.

## What did the uncertainty intervals show?

We projected the same [nominal 95% ellipse](PROJECTION_VECTOR_ELLIPSE.md) onto each axis. A positive interval lies wholly on the side of the imposed displacement. A closed interval touching zero counts as containing zero. Each row partitions the 3,839 warnings for that shift.

| Shift and projection | Positive | Contains zero | Negative |
|---|---:|---:|---:|
| Rightward, across bearing | 3,839 | 0 | 0 |
| Rightward, across course | 110 | 3,630 | 99 |
| Leftward, across bearing | 3,743 | 1 | 95 |
| Leftward, across course | 169 | 3,657 | 13 |

In the unshifted replays, 602 first warnings occurred, 3,237 replays had a usable window without a warning and 1,441 had none usable. The interval across the bearing excluded zero at 123 of 602 warnings (20.43%). This joint outcome occurred in 123 of 5,280 scheduled controls (2.33%). The two-dimensional ellipse excluded the origin at 152 warnings.

The covariance describes the simulated report noise. Optical selection, timing and calibration errors are outside that model. Conditioning on the first warning also changes the sample. The high fraction of correct signs across the bearing therefore gives no assurance of accuracy for a new flight. A shift along the course can itself produce a component across the bearing, especially in an [oblique view](VIEW_BEARING.md). The sign does not identify a displacement mechanism.

## Verification

~~~text
python -B -S -m airwatch.projection_vector_axes
python -B -S -m unittest airwatch.test_projection_vector_axes
~~~

Each row of the public frequency file refers to the anonymous row order of the [nine passage totals](metrics/projection_vector_ellipse_groups.csv). First gives the warning time in seconds, quiet or unusable. Window, prefix, normal and course correspond to the four rows of the first table. P and N denote positive and negative signed projections. Z denotes a zero point estimate or an interval containing zero. For the unshifted interval the normal points right on approach. Origin records whether the ellipse contains zero displacement. A dash marks an inapplicable field and U an unavailable comparison. Encounters gives the frequency. Counts reuse observations across shifts and histories.

The replay requires NumPy and the five existing simulation archives. It checks all three streams against the original masks, signed distances and decisions. It verifies the direction of motion and the imposed vector, then reconciles the results with the [encounter counts](metrics/projection_encounter.csv), [signed distance errors](metrics/projection_display_overlap.csv) and [ellipse classifications](metrics/projection_vector_ellipse.csv).

~~~text
python -B -m unittest airwatch.test_projection_vector_axes_study
python -B -m airwatch.projection_vector_axes_study PATH_TO_ARCHIVES
~~~

A separate calculation solved the normal equations directly in coordinates along and across the observed bearing. It propagated independent innovations in east and north through the fitted components, retaining the time gaps. It reproduced all 162 aggregate frequencies for the 15,840 scheduled outcomes across the three streams.
