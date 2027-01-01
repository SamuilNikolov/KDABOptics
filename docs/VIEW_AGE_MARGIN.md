# Why four paths accounted for the lateral warning changes

The [lateral timing comparison](VIEW_LATERAL_AGE.md) produced 636 lost warnings for one sign and 73 gains for the other at the oblique site. **All of these changes came from the four paths at 72–77 m/s.** The simulated camera range at the midpoint was proportional to horizontal speed. These four paths placed the aircraft farther away. The design cannot separate the effects of speed, range and aircraft type.

[Retrospective plan](VIEW_AGE_MARGIN_PLAN.md) · [Aggregate data](metrics/view_age_margin.csv) · [Calculation](../airwatch/view_age_margin.py) · [Tests](../airwatch/test_view_age_margin.py)

## What differed between the two groups?

Consider the 25 m lateral shift that opposed the contribution of the extra 100 ms of age to the signed bearing distance. In the oblique view the median length of the change in the scaled residual vector was nearly the same for the two groups, 1.459 and 1.464 units. Their nominal scores differed substantially. The slower group had a median score of 11.57, the faster group 6.16. The threshold was five throughout.

The [camera design](VIEW_PANEL_PLAN.md) set the midpoint horizontal range equal to the distance traveled horizontally in 43 s. At 32–44 m/s the ranges were 1,376–1,892 m. At 72–77 m/s they were 3,096–3,311 m. At a fixed angle, a given lateral displacement produces a smaller angular change at greater range. For an error in time the displacement also grows with speed. At the midpoint the ratio of horizontal travel over 100 ms to horizontal range is 0.1/43 in both groups.

## How close was each decision to changing?

Let S be the original score and D the length of the change in the two-dimensional scaled residual. D is generally different from the absolute change in score. By the triangle inequality a warning must persist if S − D is at least five. A quiet decision must persist if S + D is below five. The other cases admit a crossing under a perturbation of length at most D. We used the actual D from the two replays. The bounds are retrospective.

All rows below use the oblique site. There were 2,692 matched windows with four quiet controls from 2,880 scheduled opportunities. Each group contributes the same windows to its two lateral shifts. The score columns are medians. A crossing counts a new or lost warning when report age increased.

| Speed (m/s) | Shift relative to age term | Windows | S | D | Bound permits crossing | Changed | Paths changed |
|---|---|---:|---:|---:|---:|---:|---:|
| 32–44 | Opposed | 1,556 | 11.57 | 1.459 | 0 | 0 | 0 of 6 |
| 32–44 | Reinforced | 1,556 | 11.51 | 1.457 | 1 | 0 | 0 of 6 |
| 72–77 | Opposed | 1,136 | 6.16 | 1.464 | 743 | 636 | 4 of 4 |
| 72–77 | Reinforced | 1,136 | 6.13 | 1.461 | 745 | 73 | 4 of 4 |

For the slower paths the nominal margin ruled out a change in all but one of the two sets of 1,556 decisions. That one decision also stayed unchanged. For the faster paths almost the same number of decisions admitted a crossing for either sign. Yet the opposed shift lost 636 warnings and the reinforced shift gained 73. The bound explains where a change was possible. It does not predict the direction of the vector change.

Near the axis only three windows admitted a crossing for the opposed shift and two for the reinforced shift. One changed for each sign, both on the same path. The six slower paths retained all decisions at both sites. Counts of paths must be taken over the union of changes on a path, since multiple shifts and histories can refer to the same motion.

This analysis uses exact projected image points. It does not give a flight-independent tolerance for latency or calibrate a new threshold. The six slower and four faster trajectories are fixed design groups. All ages, perturbations and scores are simulated.

## Reproduction

~~~powershell
python -B -m airwatch.view_age_margin
python -B -m unittest airwatch.test_view_age_margin airwatch.test_view_lateral_age
~~~

The first command verifies the twelve rows, including the pooled groups and near-axis site. The second checks threshold equality, an unchanged score under a rotation, absent observations, aggregation by path and agreement with the previous warning changes. The `paths_unchanged_both` field counts paths with no change under either sign at a given site.
