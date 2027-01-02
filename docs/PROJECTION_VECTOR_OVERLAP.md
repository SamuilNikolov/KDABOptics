# One recording supplied all three sets of 96 events

**The same 96 replays of a single simulated recording accounted for 96 of 152 control exclusions, 96 of 102 negative forward intervals and 96 of 99 negative rightward intervals.** These were different simulated report histories paired with the same imagery. All three streams first warned at the same time within each replay, at 6 s in 94 histories and at 10 s in two.

[Exploratory plan](PROJECTION_VECTOR_OVERLAP_PLAN.md) · [Paired counts](metrics/projection_vector_overlap.csv) · [Recording and history totals](metrics/projection_vector_overlap_groups.csv) · [Exposure reuse](metrics/projection_vector_overlap_uses.csv) · [Public calculation](../airwatch/projection_vector_overlap.py) · [Archive calculation](../airwatch/projection_vector_overlap_study.py)

## Which observations coincide?

The [first-warning analysis](PROJECTION_VECTOR_ELLIPSE.md) found three equal counts in one of nine simulated development passages. We selected that passage after seeing the counts. It supplied five recordings and 480 replays. The other eight passages supplied 50 recordings and 4,800 replays. Each replay paired a recording with one report history. We reused the same report errors, losses, image times and original optical selection in the three streams.

A control event required an unshifted warning with the origin outside the nominal ellipse. A displaced event required a warning with the entire projected interval below zero along the imposed shift of 25 m. Each stream used its own first warning. A dash means that the event did not occur, including when there was no warning.

| Control exclusion | Negative forward | Negative rightward | Selected passage | Other eight |
|---|---|---|---:|---:|
| – | – | – | 384 | 4,738 |
| – | – | Yes | 0 | 3 |
| – | Yes | – | 0 | 3 |
| – | Yes | Yes | 0 | 0 |
| Yes | – | – | 0 | 53 |
| Yes | – | Yes | 0 | 0 |
| Yes | Yes | – | 0 | 3 |
| Yes | Yes | Yes | 96 | 0 |

All 96 report histories for that recording contributed. As a follow-up check we counted the camera exposures used by the fits. Counting each report and image pair once across the three streams gave **342 pairs drawn from 46 distinct exposures**. One exposure entered 25 histories. The warning windows themselves supplied 341 pairs. One earlier isolated pair entered a fit. The 96 replays characterize sensitivity to repeated report errors and timing on one recording. They cannot establish a frequency across independent flights.

## What changes with the simulated reference point?

We replaced the measured image point by the [projected aircraft origin](PROJECTION_ANCHORS.md) at the same exposure. We retained the original track choice, report membership and cutoff even if a warning disappeared. We recomputed the bearings, distances, ordinary least squares estimate and covariance using all valid pairs through that cutoff. We separately rescored the original four-receipt window using the substitute point.

Within the 96 replays, **all 96 control warnings and all 96 forward warnings cleared in those windows. All 96 rightward warnings remained.** In 95 replays the control ellipse now contained the origin and both projected intervals ceased to be negative. In one replay the control ellipse still excluded the origin and the forward interval remained negative despite the quiet windows. No rightward interval remained negative. One became strictly positive and the other 95 contained zero.

That distinction matters for this recording. Disappearance of a negative interval usually left the sign unresolved. Changing the measured point can affect the warning, the fit and the uncertainty in different ways. The projected origin requires simulation truth. The comparison cannot distinguish a localization error from a choice of reference point or a track association error.

## Coverage and paired changes

The last column counts warnings in the same window after substitution. Each row partitions the original schedule into no usable window, usable without a warning and at least one warning. No original or substitute fit at an original warning failed the rank check.

| Passage set and stream | Scheduled | Unusable | Quiet | Warned | Still warned |
|---|---:|---:|---:|---:|---:|
| Selected, control | 480 | 288 | 93 | 99 | 3 |
| Selected, forward | 480 | 288 | 93 | 99 | 2 |
| Selected, rightward | 480 | 288 | 0 | 192 | 192 |
| Remaining, control | 4,800 | 1,153 | 3,144 | 503 | 464 |
| Remaining, forward | 4,800 | 1,153 | 2,648 | 999 | 893 |
| Remaining, rightward | 4,800 | 1,153 | 0 | 3,647 | 3,647 |

The next table counts classifications among the original warnings whether or not the window still warned. Losses and gains refer to the indicated property of the ellipse. The last column also requires the same window to warn after substitution.

| Passage set and property | Original | Lost | Gained | Substitute | Substitute and warning |
|---|---:|---:|---:|---:|---:|
| Selected, control excludes origin | 96 | 95 | 0 | 1 | 0 |
| Selected, forward above zero | 0 | 0 | 0 | 0 | 0 |
| Selected, forward below zero | 96 | 95 | 0 | 1 | 0 |
| Selected, rightward above zero | 1 | 0 | 1 | 2 | 2 |
| Selected, rightward below zero | 96 | 96 | 0 | 0 | 0 |
| Remaining, control excludes origin | 56 | 1 | 0 | 55 | 49 |
| Remaining, forward above zero | 20 | 2 | 0 | 18 | 15 |
| Remaining, forward below zero | 6 | 0 | 0 | 6 | 4 |
| Remaining, rightward above zero | 109 | 1 | 1 | 109 | 109 |
| Remaining, rightward below zero | 3 | 0 | 1 | 4 | 4 |

In the remaining passages, 55 of 56 control exclusions persisted. Six of those 55 occurred in windows that no longer warned. All six negative forward intervals persisted. The rightward count above zero remained 109, with one loss and one gain. The strong response to substitution in the selected passage did not recur throughout the panel.

These comparisons condition on the original first warning. They give no estimate of the number or timing of first warnings if a different optical tracker were used throughout. The covariance describes simulated report error alone and gives no conditional coverage guarantee after selection.

## Reproduction

~~~text
python -B -S -m airwatch.projection_vector_overlap
python -B -S -m unittest airwatch.test_projection_vector_overlap
~~~

Each row of the first file is a frequency for a combination of outcomes. For each stream, first gives the original warning time in seconds, quiet or unusable. Fit and ref give the measured and substitute classifications. In and out indicate whether the ellipse contains the origin. Above, below and zero describe the projected interval. Missing denotes an unavailable fit. Block gives the substitute decision in the original window, W for warning or Q for quiet. A dash marks an inapplicable field. The next file counts recordings and histories in the triple intersection. The final file counts exposures by the number of fits and warning windows using them, once across coincident streams.

The public checks reconcile original decision times with the [schedule](metrics/projection_vector_schedule.csv), classifications with the [ellipse counts](metrics/projection_vector_ellipse.csv) and event totals with [passage margins](metrics/projection_vector_ellipse_groups.csv). Confirming which observations coincide requires the six original simulation archives.

~~~text
python -B -m unittest airwatch.test_projection_vector_overlap_study
python -B -m airwatch.projection_vector_overlap_study PATH_TO_ARCHIVES
~~~

The archive comparison reproduced the 125 earlier decision cells and nine passage totals, checked both sets of residuals against the archived decisions and checked translation by the applied vector on each fitted prefix. A separate calculation intersected two planes through the camera for each bearing, propagated the underlying independent report innovations through the normal equations and adjusted the original residuals by the change in image point. It reproduced all 81 paired cells and the exposure multiplicities.
