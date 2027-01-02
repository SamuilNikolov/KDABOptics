# Which frames have to stay fixed for a warning to persist?

Of the 920 new warnings for a 25 m forward displacement, **828 persisted throughout a common ±25 ms change to the requested image times**. In 825 of those 828 windows, the same reports contributed throughout, yet no report kept the same frame throughout. A warning can therefore persist even when its optical measurements change.

[Analysis plan](PROJECTION_FRAME_SUPPORT_PLAN.md) · [Counts](metrics/projection_frame_support.csv) · [Replay](../airwatch/projection_frame_support_study.py) · [Public calculation](../airwatch/projection_frame_support.py) · [Tests](../airwatch/test_projection_frame_support.py)

## What the camera comparison used

This reanalysis uses the [existing retiming experiment](PROJECTION_RETIMING.md). It starts with the same 920 previously quiet windows that warned after the forward displacement. All 920 retained enough matched reports over the full interval. The control must stay quiet and the displaced stream must warn on the same reports as the control at each offset. The contributing reports can change with the offset. A fixed pair requires one report to contribute with the same exposure throughout the interval. A persistent warning need only satisfy the decision rule throughout.

| Common offset | Every pair fixed | Same reports, no fixed pair | Persistent among those with no fixed pair and the same reports | Persistent overall | Lost to control warning | Lost to displaced score below five |
|---|---:|---:|---:|---:|---:|---:|
| Zero | 920 | 0 | 0 | 920 | 0 | 0 |
| ±1 ms | 523 | 397 | 361 | 884 | 2 | 34 |
| ±10 ms | 348 | 570 | 525 | 875 | 4 | 41 |
| ±20 ms | 0 | 916 | 827 | 830 | 7 | 83 |
| ±25 ms | 0 | 916 | 825 | 828 | 9 | 83 |

The final three columns partition the same 920 windows. A control warning takes precedence over a loss of the displaced warning. At ±25 ms two persistent windows kept exactly one pair throughout and a third persistent window changed report membership. Those three account for the difference between 825 and 828. All five intervals use the same nine development passages. Neither windows nor offsets are independent trials.

## The planned comparison had no partially fixed forward windows with two fixed pairs

Among windows with unchanged report membership and at least two fixed pairs, **no original forward warning was lost**. The numerator is zero on every passage. The pooled percentage of all scheduled windows, the equally weighted percentage and each omission estimate are therefore zero. The denominator for this percentage is 15,840 scheduled windows, including abstentions.

The conditional comparison is more limited. At ±1 ms all 523 qualifying windows retained every pair. At ±10 ms the same was true of the 348 qualifying windows. At ±20 and ±25 ms none qualified. Thus no tested radius supplied a forward warning with two fixed pairs, a changing third pair and unchanged report membership. The [constructed example](ROOFTOP_EPOCH.md#two-stable-pairs-can-accompany-a-change-in-the-warning) remains a mathematical possibility. An empty subset cannot establish invariance in the field.

## Why ±1 ms matters here

The 1 Hz receipts and 30 Hz nominal exposures share a time grid. A fixed estimated age in multiples of 25 ms can make successive requests fall exactly halfway between frames. Moving every request slightly later can resolve several ties at once. Of 397 original forward windows with no fixed pair at ±1 ms, 361 retained the new warning. The other 36 account for 36 of the 92 losses over ±25 ms. In the [separate tie comparison](PROJECTION_FRAME_TIE.md), the later convention lost 36 new warnings and gained nine. This left 893, a net reduction of 27. The forward decisions under the later rule agreed with those one tick after zero. The control decisions need not agree because crossing a tolerance boundary can remove a match.

The interval calculations use a common offset on the requested image time and fixed measured tracks. On this grid a radius of 1 ms tests the same assignments as any positive radius below 1/120 s. That property depends on the discrete simulation schedule. It cannot determine the clock precision required on the roof. Use the actual exposure intervals and [track-specific timing checks](ROOFTOP_VALIDATION.md) for the pilot.

## Reproduction

Run `python -B -S -m unittest airwatch.test_projection_frame_support` to check the published aggregates and the choice of time samples against exact partitions of 635 generated schedules and intervals. These tests are also part of `python -I -S -B paper/verify.py`.

The CSV contains 250 disjoint cells within their respective comparisons and 25 overlapping subtotals. Group by axis, shift and radius. Sum only rows with integer `fixed` values. Rows marked `2+` summarize unchanged membership with at least two fixed pairs. Their percentages describe losses in that subset per scheduled window. The omission range drops one passage at a time after equal weighting. The unshifted arm counts control warnings instead of new warnings. The four displacement arms use a quiet control at each offset.

With the original private archive and NumPy, run `python -B -m airwatch.projection_frame_support_study Results/retiming.sqlite Results/frame-support.csv` using an unused CSV destination. The replay checks the stored timing settings and source versions, all 13 per-offset totals for each arm and the original ±25 ms partitions. A separate calculation intersects sets of report and frame pairs for every original forward warning and checks the decision with scalar residual norms. Repeating the calculation reproduced the same CSV bytes.
