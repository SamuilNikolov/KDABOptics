# Report age can mask a lateral discrepancy

At the oblique site, adding 100 ms of unreported age removed **636 of 2,612 warnings** for a 25 m lateral displacement whose contribution to the signed distance opposed that of the delay. For the opposite displacement the same change in age added 73 warnings and removed none. All these changes came from four of ten paths. At the near-axis site only two decisions changed across the two displacement signs.

These are paired calculations with exact image positions. Both shifts were applied separately on every path. The ten paths, two sites, position errors, packet losses and timing draws are those of the [analytical camera comparison](VIEW_GEOMETRY.md). The previous warning counts for leftward and rightward shifts were known when this exploratory [analysis plan](VIEW_LATERAL_AGE_PLAN.md) was written. No recorded images, estimated tracks or field measurements enter these results.

[Counts by view, sign and motion](metrics/view_lateral_age.csv) · [Paired differences](metrics/view_lateral_age_difference.csv) · [Geometry check](../airwatch/view_aspect.py) · [Analysis](../airwatch/view_lateral_age.py) · [Independent arithmetic checks](../airwatch/test_view_lateral_age.py)

## What determines the sign?

During the extra delay the aircraft travels roughly 3.2–7.7 m horizontally. Its older reported position lies behind its nominal position. In an oblique view part of that displacement projects onto the normal to the line of sight. A lateral offset can add to this component or act against it. We call these cases reinforced and opposed. The label describes the horizontal contributions to the [bearing distance](VIEW_BEARING.md), even though the warning uses both image coordinates.

For example, consider northbound flight and a camera to the east. If the aircraft is approaching the camera, the delay contribution opposes a leftward shift. If the aircraft is receding, it opposes a rightward shift. The midpoint labels agreed with the projection of the actual motion over 100 ms at every scheduled measurement epoch in this design. In each view the rightward shift was opposed on five paths and the leftward shift on the other five. No comparison used a warning to determine the label.

## Which windows were eligible?

The two cases used a fixed 500 ms age correction. Actual age was 500 or 600 ms plus the same jitter. Of 2,880 scheduled four-report windows, 37 lacked two reports. At nominal timing 2,746 had quiet controls in both views. With the extra 100 ms, 2,698 did. The intersection retained 2,692 windows with identical contributing reports across the four unshifted controls and both copies of each. Thus the reported change cannot come from comparing different sets of quiet controls. The restriction excludes any window that warned without displacement in any of the four conditions.

| Site | Lateral displacement | Nominal | Older | Warned at both ages | Gained | Lost | Quiet at both ages |
|---|---|---:|---:|---:|---:|---:|---:|
| Near axis | Opposed | 2,690 | 2,689 | 2,689 | 0 | 1 | 2 |
| Near axis | Reinforced | 2,691 | 2,692 | 2,691 | 1 | 0 | 0 |
| Oblique | Opposed | 2,612 | 1,976 | 1,976 | 0 | 636 | 80 |
| Oblique | Reinforced | 2,619 | 2,692 | 2,619 | 73 | 0 | 0 |

Using only aircraft-relative left and right would give a net decrease in both directions at the oblique site. The leftward offset gained 43 warnings and lost 184. The rightward offset gained 30 and lost 452. The same 73 gains and 636 losses separate by sign relative to the delay contribution. The one-sided transitions are observations on this sample. The sign of a single horizontal component does not determine the norm of the mean image residual.

## How much did individual paths matter?

For each sign, subtract the nominal warning fraction from the fraction with extra age. Then subtract the reinforced change from the opposed change. At the oblique site the pooled contrast is 100 × (−636 − 73) / 2,692 = −26.34 percentage points. Averaging the ten path contrasts with equal weight gives −24.95 points. Omission limits below are the extrema of that mean after removing each path and all its histories in turn.

| Site | Motion | Windows | Lower / tied / higher paths | Pooled, points | Equal paths, points | Single omissions, points |
|---|---|---:|---:|---:|---:|---:|
| Near axis | All | 2,692 | 1 / 9 / 0 | −0.07 | −0.07 | −0.08 to 0.00 |
| Oblique | All | 2,692 | 4 / 6 / 0 | −26.34 | −24.95 | −27.72 to −19.41 |
| Oblique | Approaching | 1,338 | 2 / 3 / 0 | −23.54 | −22.21 | −27.77 to −12.85 |
| Oblique | Receding | 1,354 | 2 / 3 / 0 | −29.10 | −27.69 | −34.61 to −15.90 |

The six tied oblique paths had no changes. This follows because there were no gains for the opposed offset and no losses for the reinforced offset. A tie requires both remaining counts to be zero. The result is concentrated despite the large number of windows. The omission ranges describe this set of motions. Speed, turn rate, height and viewing geometry vary together. Neither the two groups of five paths nor repeated report histories provide independent samples of airport traffic.

The calculation assumes that the viewing geometry and direction of flight are known. Applying a displacement to a report copy does not identify a real error in a live stream. The sign comparison cannot determine whether a discrepancy originated in position, timing, association or another source.

## Reproduce the results

Run from the repository root with NumPy. The first command checks 24 count rows and six paired contrasts. The second includes a reconstruction using the positions at each epoch, both lens bases and direct normalized projections. It repeats the sign check without reversing the bearing, since reversing both projected components preserves the sign of their product.

~~~powershell
python -B -m airwatch.view_lateral_age
python -B -m unittest airwatch.test_view_aspect airwatch.test_view_lateral_age airwatch.test_view_direction
~~~

The columns `nominal_own` and `older_own` refer to the quiet set for each timing separately. The remaining warning counts use the intersection. The rows for left and right partition the same displacement trials as the rows for opposed and reinforced. Do not combine the two partitions. An empty set has no conditional percentage.
