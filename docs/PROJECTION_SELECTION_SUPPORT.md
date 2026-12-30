# Allowing each optical track its own exposures

**No fixed assignment among the tied tracks retained the original control warning rate.** Leaving the ties unresolved yielded 756 warnings in 11,102 usable controls (6.81%). When a single leader was required for each recording and could use its own observations, the minimum was 1,313 in 15,358 (8.55%). The maximum was 4,499 in 14,847 (30.30%). The two extrema each correspond to a single assignment.

[Plan](PROJECTION_SELECTION_SUPPORT_PLAN.md) · [Aggregates](metrics/projection_selection_support.csv) · [Calculation](../airwatch/projection_selection_support.py) · [Replay](../airwatch/projection_selection_support_study.py) · [Checks](../airwatch/test_projection_selection_support.py)

## What changed

The [common-exposure calculation](PROJECTION_SELECTION.md) required every candidate to have a measurement at the same exposure. Here each candidate uses the nearest observation on its own track, within 50 ms of the estimated report epoch, no later than receipt, and with ties resolved toward the earlier image. We held the candidate fixed across all 96 report histories and all displacements within a recording. The 40 recordings with a unique leader were unchanged. We evaluated all 110,592 combinations of the two or three leaders in each of 15 tied recordings.

We retained the Guarded profile, shared age estimates, threshold of five and signed 25 m shifts. Each assignment has 15,840 scheduled windows over nine simulated passages. Each potential rate uses its own numerator and denominator. For example, dividing 4,499 by 14,592 would combine two different assignments. We compared fractions by cross multiplication.

| Endpoint | Original | Motion selection | All fixed assignments | Assignments at maximum coverage |
|---|---:|---:|---:|---:|
| Usable | 11,102 | 14,874 | 14,592–15,358 | 15,358 |
| Unshifted warnings | 756 | 1,697 | 1,313–4,499 | 1,313–3,299 |
| New forward | 920 | 1,453 | 922–1,868 | 1,346–1,868 |
| New behind | 809 | 1,233 | 809–1,596 | 1,184–1,596 |
| New right | 10,346 | 13,177 | 10,348–14,045 | 12,059–14,045 |
| New left | 10,346 | 13,177 | 10,348–14,045 | 12,059–14,045 |
| Right minus forward | 9,426 | 11,724 | 9,426–12,177 | 10,713–12,177 |

A new warning requires identical contributing reports and a previously quiet control. Contrasts are calculated within assignments. The motion column uses the earlier [image-motion rule](PROJECTION_TIE_MOTION.md). The last column covers 256 assignments. All 256 added 766 usable windows over the common-exposure analysis and changed membership in another 276. Relative to the same choices on common exposures, the control rate decreased for 18,773 assignments, stayed unchanged for 256 and increased for 91,563.

The rightward excess ranged from 59.51 to 76.88 percentage points per scheduled window, or 51.41 to 72.64 with equal passage weights. Omitting one passage at a time gave lower bounds of 45.60–56.82 points and upper bounds of 69.48–76.77 points with equal weights. All nine passages retained a positive contrast. These bounds describe sensitivity to forced track selection on repeated imagery. They neither resolve identity nor validate a field rule. The manuscript retains the original abstentions.

## Verification and reproduction

An independent reconstruction used the stored optical points and camera axes. The checks reconciled 73 candidate totals, 26 representative choices and 278 numerical summary fields. The earlier motion and shared-exposure results were reproduced. The private archive retains the masks, per-candidate timing, signed residuals, decisions, representative indices and provenance.

The public table reports rates per scheduled window except for the explicit control fractions in the control row. The `extra` and `changed` rows separate newly usable windows from changes to the report membership of previously usable windows. The `peak` columns restrict the analysis to maximum coverage. Replaying requires the matching private inputs, fresh output paths and a future UTC cutoff.

~~~powershell
python -B -m unittest airwatch.test_projection_selection_support
python -B -m airwatch.projection_selection_support_study Results/projection-set.sqlite Results/report-projection.sqlite Results/pixel-clock.sqlite Results/projection-tie-motion.sqlite Results/projection-selection.sqlite Results/projection-selection-support.sqlite Results/projection_selection_support.csv --until YYYY-MM-DDTHH:MM:SS+00:00
~~~
