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

## Analytical results

[Height851 tables](metrics/height_851/summary.csv) cover 216,000 fits, verified by `python -m airwatch.check_height`. At 3 m report noise and 30 s, each column below counts 320 stations. A false height sign means a purely horizontal change produced an interval excluding zero. The two rightmost columns add the same 10 m height change to their matched drift control.

| Model | Quiet false signs | Lateral drift false signs | East drift false signs | North drift false signs | Paired height alone | Paired with lateral drift | Paired with east drift |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Constant | 0 | 212 | 120 | 169 | 294 | 105 | 189 |
| Selected | 0 | 88 | 73 | 77 | 294 | 195 | 193 |
| Horizontal | 1 | 1 | 1 | 1 | 166 | 165 | 167 |

With height alone the constant fit recovered 256 correct signs even where the baseline withheld the full vector. The median absolute error was 1.06 m and 242 of the 294 paired estimates were within 2 m. Adding 200 ms time error left 292 paired detections. But lateral drift alone caused a false height sign in 212 stations. Model selection reduced this failure without resolving it.

Allowing horizontal drift gave the strongest protection here. With lateral drift plus height, the horizontal model contained the true height in 319 intervals while its 95th percentile absolute point error reached **271.58 m**. Large uncertainties explain how both can hold. Only 114 stations achieved a paired detection within 2 m. A sign alone is insufficient for accurate ranging. Use the horizontal result to check sensitivity to drift and withhold precise height claims on wide intervals. These are repeated analytical geometries with simulated noise.

## Recorded synthetic results

The [RecordedHeight852 tables](metrics/recorded_height_852/summary.csv) contain 40,320 comparisons verified by `python -m airwatch.check_recorded_height`. Each six-second row below starts from 288 replays. Valid estimates require verified camera support. Paired detections additionally require a correct vertical sign and a valid, quiet matched control. Error percentiles include every valid estimate, even those with an unresolved direction.

| Intervention | Valid constant | Paired constant | Paired within 2 m | Median absolute error | p95 error | Paired horizontal |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 10 m height | 211 | 144 | 98 | 1.75 m | 5.18 m | 0 |
| 25 m height | 205 | 198 | 110 | 1.74 m | 5.12 m | 5 |
| 10 m with delay | 206 | 143 | 101 | 1.79 m | 5.20 m | 0 |
| 10 m with lateral drift | 204 | 90 | 19 | 5.30 m | 10.92 m | 0 |
| 10 m with lateral step | 170 | 117 | 82 | 1.74 m | 5.18 m | 0 |

The constant model improved from 97 to 144 paired signs for 10 m height alone when extending four seconds to six. For lateral drift alone, verified false signs rose from 10 of 220 to 29 of 208 valid fits. At six seconds the unchanged noisy control produced one raw sign with unverified support and zero verified signs in 220 valid fits. The delay control produced one verified sign among 219 valid fits.

Allowing unrestricted horizontal drift removed the 29 verified false signs, at the cost of very wide intervals. For 10 m height alone their median width reached 433.89 m. The selection heuristic retained all 29 false signs. The optical discrepancy monitor can flag movement without being able to resolve which spatial component changed. Its [detection counts](REPORT_STEPS.md) answer a different question.

The [horizontal sensitivity study](ELEVATION.md) tests intermediate assumptions about horizontal error and shows how the height interval changes with each assumption.

## Local arrival stream

The CLI reads the [mixed arrival format](DELIVERY.md) from a file or standard input. It emits one JSON line per released target packet. Times refer to the report endpoint, the midpoint of the fitted interval and the actual decision time. A solution requires one second of optical observations beyond the endpoint and may be delayed further by transport. Incomplete or interrupted links must warm up again.

```powershell
$r = "Results/Recognition/weather"
python -m airwatch.delivery_replay "$r/SingleOffset835" --profile prompt --seed 0 --output "$r/axis-input.jsonl"
python -m airwatch.axis_stream --events "$r/axis-input.jsonl" --id S04 --model constant --duration 6 --hold-ms 250 --bound 0.25
```

Inspect each axis separately. `bounded` means a finite interval exists. It can be hundreds of metres wide. Read `low_m`, `high_m` and `sign` before using `estimate_m`. A sign of zero means the interval still includes zero. The point estimates have no independent field accuracy guarantee. An inconsistent fit has no usable axes.

On the [A320neo replay](DISPLACEMENT.md), the CLI matched the in-memory estimates across all 80 reports. The visual track was unchanged while the reported position shifted 25 m north and 10 m up from 4 to 12 s. In the ten fully shifted six-second windows the constant model returned a positive vertical sign every time. The median estimate was +9.83 m, with median endpoints +2.05 and +17.56 m. The first decision was available 11.30 s into the clip. Although the north point estimate had a median of +21.25 m, the median endpoints were −165.16 and +206.09 m. No north sign was resolved. Allowing arbitrary horizontal drift also left the vertical sign unresolved in all ten windows. This is one synthetic sequence with exact baseline reports and an assumed 3 m noise scale. Its overlapping windows are not independent trials.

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
