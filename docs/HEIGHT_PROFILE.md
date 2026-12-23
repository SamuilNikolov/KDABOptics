# Measuring a height discrepancy with one camera

A vertical discrepancy is the difference between reported and observed position along the local up axis. The comparison uses geometric height in a common local east, north, up frame. Camera elevation, the image-plane up component and barometric altitude are different quantities. A field test would need an independently measured camera position and alignment, synchronized clocks and compatible altitude references.

## Why estimate each component separately?

An aircraft moving almost directly toward a camera can have very uncertain horizontal range. If the measured rays are nearly level, a vertical offset can still move the image considerably. A full-vector quality gate discards solutions with poor range information even when one component is resolved. Conversely, a camera pointed up a steep approach can mix height and depth. The estimator should then expose that uncertainty.

The [clock comparison](CLOCK_AMBIGUITY.md) fits one translation and one bounded time difference to an established track. The component estimator uses the same first-order optical model, alignment uncertainty and correlated report noise. It centers the time axis at the midpoint of the selected interval. For each translation component it removes the other two and any allowed drift from the least-squares problem. If the component can vary along a null direction, the output is unbounded. Excess residual scatter also prevents release.

The reported interval is the projection of a joint cost region. At each permitted clock value, use the remaining cost allowance to expand the component estimate. Optimize the two edges over the clock domain, including boundary solutions. The default cost increase is nine times the fitted residual scale, with a scale floor of one. The sign is positive or negative only if the interval excludes zero. These are model-based sensitivity intervals. Empirical containment is measured separately.

## Competing explanations for an apparent vertical change

* **Constant** fits a single translation.
* **Horizontal** also fits a constant drift rate in east and north.
* **Linear** permits drift in all three axes. The target is then the midpoint translation.
* **Lateral** permits drift across the changing camera sightline along the horizontal tangent. This matches one of the simulator's interventions particularly well.
* **Selected** compares the constant, lateral and horizontal residual costs. Lateral adds nine and horizontal adds twelve times the respective residual scale as penalties. The lowest penalized cost wins. The heuristic can choose an approximate model and introduce bias. The same observations drive selection and estimation.

## Evaluation

Height851 reuses the 320 analytical development stations and report draws of Clock845. Each station includes three noise scales, three durations, 15 interventions and five fitting strategies. The first ten interventions reproduce the original cases at ±250 ms. New cases add pure east and north drift at 2 m/s, 10 m up combined with east or lateral drift, and 10 m up combined with 200 ms time error. This tests sustained discrepancies over the whole interval. A height change already present at the start is different from the [abrupt step problem](REPORT_STEPS.md).

RecordedHeight852 repeats the fixed endpoint of RecordedClock846 using independently tracked synthetic imagery. It retains the same packet, durations, two-second optical fits, 24 clips, 12 paired report draws and ±250 ms domain. It also tests 25 m up and combinations of 10 m up with delay, lateral drift or a 25 m lateral step. No reference ID enters the fit. Only verified optical support earns measurement credit. Missing support and invalid estimates remain in the overall denominator.

For both studies, a paired detection needs the correct sign and a valid control whose interval contains zero. For combinations, use the corresponding horizontal or timing discrepancy alone as the control. The radial intervention varies with the sightline and has no constant height target. It receives no height error score. Clock-study vector counts are included only where that baseline ran. A measured vertical difference cannot establish a cause.

## Local reproduction

Run the two clock studies first. Use the research dependencies, local cached inputs and fresh destinations. Allow each campaign to finish before starting the next.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m airwatch.height_campaign "$r/Clock845" "$r/Height851" --until $until
python -m airwatch.height_report "$r/Clock845" "$r/Height851" --publish "$r/Height851Tables"
python -m airwatch.recorded_height_campaign "$r/Cadence836" "$r/RecordedClock846" "$r/RecordedHeight852" --until $until
python -m airwatch.recorded_height_report "$r/Cadence836" "$r/RecordedClock846" "$r/RecordedHeight852" --publish "$r/RecordedHeight852Tables"
```
