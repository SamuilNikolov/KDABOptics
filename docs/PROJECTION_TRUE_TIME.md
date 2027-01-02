# What changed when the camera requested the correct position time?

**With an extra 100 ms of report age, a 25 m forward displacement lost 241 warnings and gained none under the original timing rule. When the exact simulated position times were supplied, it lost 25 and gained 16.** These paired counts use 9,992 windows with identical reports and quiet controls under both rules and at both ages. The [joint outcomes](#which-windows-accounted-for-the-difference) distinguish the original losses from the changes on other windows.

[Retrospective plan](PROJECTION_TRUE_TIME_PLAN.md) · [Replacement of the time estimate](metrics/projection_true_time.csv) · [Paired effect of extra age](metrics/projection_true_time_age.csv) · [Replay](../airwatch/projection_true_time.py) · [Independent check](../airwatch/projection_true_time_reference.py)

## What changed in the replay?

The original [age correction](PROJECTION_CLOCK_AUDIT.md) was estimated from separate turns of other simulated aircraft. The additional replay supplied the position epoch, including the individual jitter and any additional age, solely to select the nearest available exposure. The original two-second optical selection, measured image points, 50 ms tolerance, earlier-frame tie rule, report noise, losses and five-unit threshold were unchanged. Each of the 55 recordings retained its own frozen track or its original abstention. No simulated coordinates identified a track.

The timestamp is exact in this comparison. The observation remains a detector output at a discrete exposure. The archived [500 ms correction](REPORT_PROJECTION.md) leaves jitter unresolved and the [analytical camera comparison](VIEW_GEOMETRY.md) uses exact projected image points. These are different experiments.

## First hold the reports fixed and change the requested images

Each timing rule was applied to 15,840 scheduled windows at each age. The table counts unshifted warnings and new warnings for a forward shift on each rule's own usable windows. A new warning requires a quiet control with the same reports. Each arm had the same usable windows as its own control.

| Target age | Request time | Usable | Control warnings | New forward | New behind |
|---|---|---:|---:|---:|---:|
| Nominal | Estimated | 11,102 | 756 | 920 | 809 |
| Nominal | Exact epoch | 11,101 | 742 | 929 | 801 |
| Extra 100 ms | Estimated | 11,102 | 770 | 698 | 982 |
| Extra 100 ms | Exact epoch | 11,115 | 732 | 928 | 805 |

At nominal timing 13 windows were usable only with the estimate, 12 only with exact epochs and 152 under both rules with different contributing reports. The corresponding counts with extra age were 8, 21 and 261. At nominal timing 4,726 windows were unavailable under both rules. With extra age there were 4,717.

Requiring identical contributing reports left 10,937 windows at nominal timing, of which 232 used identical exposures throughout. Replacing the estimate removed 22 control warnings and added eight. It removed 78 new forward warnings and added 87. With extra age, 10,833 windows had identical reports, including 69 with unchanged frames. Replacing the estimate removed 59 control warnings and added 24. It removed 26 new forward warnings and added 252. These comparisons hold the simulated reports fixed within each age condition.

## Then hold the comparison set fixed and change report age

There were 10,710 windows with the same reports under all four combinations of timing rule and age. Control warnings rose from 671 to 685 under estimated timing and fell from 657 to 650 under exact timing. Excluding the union of control warnings left 9,992 windows. A window with a control warning in any of the four conditions cannot enter the following comparison.

| 25 m shift | Request time | Nominal | Extra 100 ms | Gained | Lost | Net |
|---|---|---:|---:|---:|---:|---:|
| Forward | Estimated | 904 | 663 | 0 | 241 | −241 |
| Forward | Exact epoch | 898 | 889 | 16 | 25 | −9 |
| Behind | Estimated | 764 | 973 | 209 | 0 | +209 |
| Behind | Exact epoch | 744 | 740 | 6 | 10 | −4 |
| Right or left, each | Either rule | 9,992 | 9,992 | 0 | 0 | 0 |

For the forward shift, subtracting the change with estimated times from that with exact times gives 232/9,992, or 2.32 percentage points. The difference was positive on eight passages and zero on one. Weighting each passage equally gave 4.02 points (3.10 to 4.52 on omitting one passage). For the rearward shift the difference was −2.13 points pooled and −3.79 with equal weights (−4.25 to −3.08 on omission). All nine passages had negative differences. The omission ranges describe the particular development passages.

The four-control restriction conditions on outcomes in the simulation. It isolates the direction comparison on a common set. The monitor cannot identify this set from an incoming stream. On all 10,710 matches, including control warnings and counting new warnings relative to each condition's own control, the forward changes were −220 and −3. This sample differs from [11,092 windows](PROJECTION_AGE_PAIRS.md) retained under perturbations of the original request time.

The comparison also shows a limit of timing information. Even with exact epochs, 742 of 11,101 usable controls warned at nominal timing. Errors in reported positions and measured image points remain. The simulated timing intervention cannot establish the source of a discrepancy, the accuracy of a field timestamp or the performance of a live receiver.

## Which windows accounted for the difference?

For each window compare its two decisions before and after the increase in report age. A warning can persist, appear, disappear or remain absent. The rows use estimated times and the columns use exact times. All cells refer to the same 25 m forward displacement on the 9,992 windows with four quiet controls.

| Estimated time | Quiet twice | Gained | Lost | Warned twice | Total |
|---|---:|---:|---:|---:|---:|
| Quiet twice | 9,010 | 10 | 13 | 55 | 9,088 |
| Gained | 0 | 0 | 0 | 0 | 0 |
| Lost | 68 | 5 | 10 | 158 | 241 |
| Warned twice | 0 | 1 | 2 | 660 | 663 |
| Total | 9,078 | 16 | 25 | 873 | 9,992 |

Of the 241 windows that lost a warning with estimated timing, 158 warned at both ages with exact timing. In 68 the forward displacement no longer produced a warning at either age. Ten lost a warning under both rules and five changed from a loss to a gain. The other 15 losses under exact timing occurred in different windows. Thus the reduction in net losses from 241 to nine cannot be interpreted as recovery of 232 original warnings.

For the 25 m rearward displacement, estimated timing gave 209 gains under additional age. With exact timing, 150 of those windows were quiet at both ages, 51 warned at both ages, three still gained a warning and five lost one. These outcomes depend on the measured anchor at each selected frame. They do not establish which warning is correct in a field recording.

The [joint table](metrics/projection_true_time_joint.csv) includes all sixteen outcomes per displacement, including zero counts. Its control rows cover all 10,710 matches. The control cell with no warning in any of the four conditions supplies the 9,992 windows used for each displacement. Check the margins against the earlier comparison using `python -B -S -m airwatch.projection_true_time_joint`. To reconstruct the joint cells, supply the archives directory without `-S`. Marginal counts alone do not identify the cells.

## Reproduction

~~~powershell
python -B -S -m unittest airwatch.test_projection_true_time_summary airwatch.test_projection_true_time_joint
python -B -m unittest airwatch.test_projection_true_time
python -B -m airwatch.projection_true_time ARCHIVE_DIRECTORY
python -B -m airwatch.projection_true_time_reference ARCHIVE_DIRECTORY
~~~

The first command checks the public tables against the original warning counts and verifies the paired partitions. The second uses generated comparisons. The final commands require the private v1 pixel-clock and report-projection archives and the optical replay environment. The replay verifies the stored inputs, frame selections, missing reasons, original masks and residuals. The independent computation uses integer comparisons of exposure distances, direct perspective division and scalar sums of image residuals. It checks all 316,800 combinations of scheduled window, age, timing rule and displacement, including windows with no decision. Neither command exports raw data.

In the first CSV, `common` requires the same contributing reports for both rules at a given age. The `before` and `after` counts refer to estimated and exact times. In the second CSV those counts instead refer to nominal and increased age within a rule. The `matched` rows count events relative to each condition's own control. The `quiet` rows require all relevant controls to be quiet. The control event is an unshifted warning throughout.
