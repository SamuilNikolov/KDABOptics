# Paired camera experiment status

The [design](VIEW_PANEL_PLAN.md) and its implementation were committed before the first capture. The private freeze binds ten paths, two poses each, the recognition profiles, timing rules and simulated reports. All ten packet archives regenerated exactly. The smallest lower bounds on centerline separation were 118.67 m from the corresponding default circuit, 122.57 m from the pilot and 132.05 m between new trajectories. The worst planned static envelope margin was 82.53 px.

**No rendered evaluation data yet.** The first offscreen launch stopped on the host's storage reserve before retaining an exposure. The incomplete attempt remains in the acquisition log. No path, setting, model or endpoint changed. Resume at the original first view with the permitted technical retry when the storage and memory margins permit. This resource interruption is not an optical failure. The [engineering pilot](NEW_FLIGHT_PILOT.md) is excluded.

The [analytical control](VIEW_GEOMETRY.md) for all ten paths is complete. It assumes exact image positions at all required times. It gives no evidence about track acquisition or recognition on the pending recordings.

## How to read the paired comparison

The [counting code](../airwatch/view_panel_stats.py) keeps the two cameras separate through the per-view warning decision. Each scheduled opportunity falls into exactly one of five groups.

* Neither condition has enough evidence.
* Only the control has enough evidence.
* Only the displaced condition has enough evidence.
* Both can be checked but the included reports differ.
* Both can be checked on the same reports.

The last group splits into newly warned, cleared, both warned and both quiet. The primary contrast uses all scheduled windows. The restricted contrast additionally requires a quiet usable control in both views and identical packet masks across both views and conditions. When no such opportunity exists the restricted contrast is undefined. The output gives the number of contributing flights alongside the pooled restricted rate.

The [tests](../airwatch/test_view_panel_stats.py) check threshold equality, changed masks, missing reports, absent common support and the effect of omitting a flight or a whole aircraft type. The omission ranges describe sensitivity to the particular flights selected. They are not confidence intervals.

```powershell
python -B -m unittest airwatch.test_view_panel_stats airwatch.test_view_panel
```
