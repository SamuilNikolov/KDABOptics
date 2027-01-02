# Sensitivity to the choice of controls

For a 25 m forward displacement, the timing contrast was **2.32 percentage points on 9,992 windows with four quiet controls and 2.03 points on all 10,710 matched windows**. Counting every warning on the displaced reports gave 2.18 points. The sign persisted in [all 64 repeats](#direct-counts-on-the-original-panel-and-the-64-repeats) under each definition. The size of the contrast depends on the control restriction.

[Original timing comparison](PROJECTION_TRUE_TIME.md) · [Paired counts](metrics/projection_true_time_age.csv) · [Counts by rule and age](metrics/projection_true_time.csv) · [Joint control counts](metrics/projection_true_time_joint.csv) · [Reconstruction](../airwatch/projection_timing_selection.py)

## What changes when the other 718 windows enter?

A new warning requires a warning on the shifted reports and a quiet control in that same condition. Table IV also requires quiet controls in the other three conditions. The following comparison keeps the contributing reports identical across timing rules and ages. The second row is the complement of the first within the third.

| Set | Windows | Estimated nominal | Estimated older | Exact nominal | Exact older | Difference in changes |
|---|---:|---:|---:|---:|---:|---:|
| Four quiet controls | 9,992 | 904 | 663 | 898 | 889 | 232 |
| At least one control warning | 718 | 12 | 33 | 27 | 33 | −15 |
| All matched | 10,710 | 916 | 696 | 925 | 922 | 217 |

The last column subtracts the estimated-time change from the exact-time change. Each change compares 100 ms of added age with nominal age. In the 718 additional windows, estimated timing gave 21 more new warnings and exact timing gave six more. The net contribution was therefore −15. Only a **new** warning enters these counts. A control warning prevents credit for that condition even if the displaced reports also warn.

To separate the two arithmetic effects, first divide 232 by 10,710 instead of 9,992. This lowers the contrast by 0.156 percentage points. Then include the −15 from the added windows. This lowers it by a further 0.140 points. The partition depends on this order. The total change of −0.296 points is independent of order. Neither comparison estimates how often a single receiver will detect an error.

## What can the published totals establish about all warnings?

The aggregate data also give a check that does not require the control to be quiet. In a given condition let C be all unshifted warnings, W all displaced warnings and N new warnings. Then B = W − N counts warnings shared by the two streams. Let c and n be the unshifted and new counts on the 10,710 matched windows. At most C − c shared warnings can fall outside this set. The displaced count on it therefore lies between n + max(0, B − (C − c)) and n + min(B, c).

| Timing rule | Report age | Minimum forward warnings | Maximum forward warnings |
|---|---|---:|---:|
| Estimated | Nominal | 1,536 | 1,587 |
| Estimated | Extra 100 ms | 1,293 | 1,378 |
| Exact | Nominal | 1,545 | 1,582 |
| Exact | Extra 100 ms | 1,534 | 1,572 |

Combining the adverse endpoints gives a lower bound of 110 warnings (1,534 − 1,582 − 1,378 + 1,536) and an upper bound of 321. The resulting range of 1.03 to 3.00 percentage points describes incomplete information in the aggregate tables. The endpoints need not be jointly attainable. This calculation includes no sampling model.

The 25 m rightward case illustrates why these distinctions matter. Every shifted window warned across all four conditions on the common set, so the change in total warnings was zero. Counting only new warnings gives a contrast of 21/10,710, entirely due to changes in the controls. Restricting the comparison to four quiet controls gives zero again. This conclusion about all warnings applies to the rightward direction only.

## Reproduction and follow-up

~~~powershell
python -B -S -m airwatch.projection_timing_selection
python -B -S -m unittest airwatch.test_projection_timing_selection
~~~

Both commands use the public tables and standard Python. The tests enumerate every assignment of control warnings, shifted warnings and membership in a small population, then check the three sets and both tables above.

The [previous repeats](PROJECTION_TRUE_TIME_REPEATS.md) describe the conditional response on four quiet controls. For a direct check, retain those 64 redraws of the full panel, the original separately, and the same frozen selections. Compare the three definitions within each panel for 25 m forward and rightward. Use a common denominator for all warnings and condition-specific new warnings, then restrict to four quiet controls for Table IV. Keep unusable windows separate. Verify the original all-warning counts against the bounds above. Report the mean, sample standard deviation and observed range of each paired contrast, including the change caused by the restriction. Check the rightward control explanation independently in each repeat.

## Direct counts on the original panel and the 64 repeats

The [replay](../airwatch/projection_timing_selection_study.py) counted all warnings for 25 m forward on the same 10,710 windows. With estimated timing these fell from 1,537 to 1,293. With exact timing they fell from 1,545 to 1,534. All four counts are inside the bounds derived above. The difference between the two changes was 233 warnings, or 2.18 points. This includes warnings already present on the corresponding control.

In the following table the first three rows compare 100 ms of added age with nominal age. Values are differences in percentage points, exact minus estimated. The last row subtracts the second row from the third within each repeat. A positive value there means that requiring four quiet controls increased the estimated contrast. The first column of numbers uses the original reports only.

| Forward warning definition | Original | Repeat mean | Sample SD | Minimum | Maximum |
|---|---:|---:|---:|---:|---:|
| All warnings, matched reports | 2.18 | 2.14 | 0.23 | 1.68 | 2.71 |
| New warnings, matched reports | 2.03 | 1.90 | 0.26 | 1.44 | 2.49 |
| Four quiet controls | 2.32 | 2.25 | 0.24 | 1.76 | 2.81 |
| Effect of requiring four quiet controls | 0.30 | 0.36 | 0.09 | 0.15 | 0.59 |

Each repeat contributed between 10,691 and 10,825 matched windows. Requiring four quiet controls left 9,968 to 10,223. In each repeat the restriction increased the forward contrast. The average increase, 0.36 points, uses the unrounded differences. The counts for 25 m rightward reached the full matched denominator in all four conditions for every repeat. The contrast for new rightward warnings was therefore the negative of the unshifted contrast in each repeat. This identity does not require the control rates to be equal.

All three comparisons use repeated histories on the same nine simulated passages. Even the count of all displaced warnings depends on the matched sample. It cannot establish operational sensitivity, a real-world false alarm rate or the origin of a position error.

[Aggregate replay results](metrics/projection_timing_selection.csv) · [Generated examples](../airwatch/test_projection_timing_selection_study.py)

~~~powershell
python -B -m unittest airwatch.test_projection_timing_selection_study
python -B -m airwatch.projection_timing_selection_study ARCHIVE_DIRECTORY
~~~

The last command uses the same four private archives as the [timing replay](PROJECTION_TRUE_TIME_REPEATS.md#verification). It checks the paired contrasts, the unshifted and rightward counts, and the previously published quiet subset. The CSV scopes `raw`, `new` and `quiet` correspond to the first three rows above. In each case `matched` is the denominator used for that row. The `pooled_pp` figures use all qualifying windows within a repeat. The `equal_pp` figures average the nine passage rates.
