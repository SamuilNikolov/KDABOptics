# Does gaining a forward warning cost a rightward warning?

**In 2,015 of 2,045 windows that gained a forward warning at the oblique site, the rightward displacement still triggered a warning at both sites.** In 29 the rightward warning disappeared. In one, neither site warned for the rightward displacement. These counts compare two separate changes to each position report, one 25 m forward and the other 25 m right.

The image points are exact projections on ten simulated paths. The two sites use the same reports and score each displacement separately. This calculation contains no measured tracks, camera outages or association errors. It cannot establish how often a real camera would issue a warning.

[Retrospective plan](VIEW_DIRECTION_PLAN.md) · [Earlier site comparison](VIEW_GEOMETRY.md) · [Counts and omission ranges](metrics/view_direction.csv) · [All transitions](metrics/view_direction_cells.csv) · [Calculation](../airwatch/view_direction.py) · [Tests](../airwatch/test_view_direction.py)

## What changed at the oblique site?

The nominal calculation corrects for 500 ms of position age. It retains the simulated jitter, position error and losses. Each of the ten paths contributes 96 histories of three scheduled windows. Of the 2,880 windows, 37 lacked two reports. Another 97 warned without displacement in at least one view. The remaining 2,746 had the same contributing reports and quiet controls in both views.

Each cell counts a matched window once. Rows describe which of the two displacements triggered a warning near the flight axis. Columns give the same comparison at the oblique site. “Both” means that each displacement triggered its own warning in a separate replay.

| Near axis / oblique | Neither | Forward only | Right only | Both | Total |
|---|---:|---:|---:|---:|---:|
| Neither | 2 | 1 | 0 | 0 | 3 |
| Forward only | 0 | 0 | 0 | 0 | 0 |
| Right only | 62 | 29 | 477 | 2,015 | 2,583 |
| Both | 0 | 0 | 0 | 160 | 160 |
| Total | 64 | 30 | 477 | 2,175 | 2,746 |

Forward warnings increased from 160 to 2,205. All 160 that occurred near the axis recurred obliquely. Rightward warnings decreased from 2,743 to 2,652. Of the 91 lost rightward warnings, 29 coincided with a gain for the forward shift. In the other 62 neither shift triggered a warning obliquely.

For each site subtract the forward count from the rightward count and divide by 2,746. The difference fell from 2,583/2,746 to 447/2,746, a reduction of 77.79 percentage points. Omitting one path at a time gave reductions of 75.64 to 80.35 points. These are descriptive ranges over the ten paths. The primary [site comparison](VIEW_PANEL_PLAN.md) concerns only the forward displacement and divides by all 2,880 scheduled windows.

## Does extra report age change the same windows?

Adding 100 ms of age without changing the correction left 2,698 windows with quiet controls at both sites. The intersection with the nominal comparison contained 2,692 windows across all ten paths. The following counts use this fixed intersection for both rows. A gain means a forward warning at the oblique site when the near-axis view was quiet for the forward shift.

| Added age | Forward near | Forward oblique | Right near | Right oblique | Forward gains | Gains with loss of rightward warning |
|---|---:|---:|---:|---:|---:|---:|
| 0 ms | 153 | 2,152 | 2,689 | 2,598 | 1,999 | 29 |
| 100 ms | 117 | 1,604 | 2,690 | 2,176 | 1,487 | 1 |

Of the 1,999 nominal gains, 1,451 recurred with added age and 548 disappeared. Another 36 appeared only with added age. The net decrease of 512 therefore understates the number of windows that changed. The difference between rightward and forward warnings narrowed by 77.64 points at nominal age and 74.33 points with added age. The corresponding ranges after omitting one path were 75.48–80.24 and 72.32–82.46 points.

The same angular residual may arise from different position errors. In particular, greater sensitivity to a forward error can increase the apparent lateral discrepancy inferred from a single bearing. The [signed distance analysis](VIEW_BEARING.md) quantifies that effect. Neither the warning nor its direction identifies a cause.

## Reproduce the comparison

Run from the repository root with NumPy. Both commands use public inputs only. The first checks all 68 rows. The tests independently sum the projected offsets for each retained receipt, reconstruct the transitions and check the totals against the earlier site and direction counts.

~~~powershell
python -B -m airwatch.view_direction
python -B -m unittest airwatch.test_view_direction airwatch.test_view_geometry airwatch.test_view_panel_stats
~~~

In the `scope` column, `within_age` uses each timing condition's quiet intersection and `both_ages` requires all four controls to be quiet. Only the latter defines `gain_shared` and `gain_unique`. The signed `gap_change_pp` is the oblique right-minus-forward difference less the near-axis difference, in percentage points. When omitting a path, remove all its histories and divide by the number of remaining eligible windows. Empty comparisons have no percentage.
