# How much displacement is supported by one camera?

A camera and a report can disagree by a measurable distance across the sightline even when the camera cannot determine depth. The useful outputs are signed right and up components, a range of plausible **transverse magnitudes**, and a record of whether the interval includes zero. These quantities refer to a short rolling average. Camera up differs from altitude, and a lower bound of zero leaves agreement possible.

## Geometry

For each active window take the mean of the reported displacement from the measured ray, expressed in the local right and up axes at each packet. Call the mean y. Approximate optical motion v from the change in unit bearings divided by the time span, projected at the latest ray and scaled by reported range. As the allowed timing shift varies from −b to +b, the possible centers y − vτ trace a line segment. Expand it by a disk of radius r to allow for measurement noise.

* The lower magnitude is the closest distance from the origin to the segment, minus r, floored at zero.
* The upper magnitude is the larger distance to either endpoint, plus r.
* Each signed component ranges from its mean minus the absolute motion allowance and r to its mean plus those terms. The component box includes corners outside the joint region. Test containment with the distance to the segment.

For example, a mean of +10 m right and −4 m up, optical velocity of +20 m/s right, ±250 ms time uncertainty and a 2 m disk radius gives a right interval of 3 to 17 m and an up interval of −6 to −2 m. The magnitude ranges from 4.40 to 17.52 m. The line segment represents one common timing shift **within each averaging window**. Separate windows may admit different shifts. The [longer clock comparison](CLOCK_AMBIGUITY.md) tests a single offset across a longer interval.

This model uses the report for range scaling. A radial error can affect that scale while leaving the optical bearing unchanged. The calculation does not supply independent depth or identify the source of a discrepancy.

## Development protocol

The study reuses the [analytical circuit geometry](PHASE_SENSITIVITY.md) and the same 5 Hz measurement model. There are five aircraft, eight phases, eight stations per aircraft and phase, five measurement conditions, ten report cases, two timing allowances and four ways of scaling the noise. These yield 128,000 comparisons, with 45 overlapping two-second averages in each nine-second evaluation. All use a continuous known correspondence, including during turns. There is no visibility simulation or image recognition here.

Use a default radius of four times the modeled standard deviation. Combine nominal 3 m position uncertainty with correlation 0.9 at 200 ms, independent 0.02° angular noise and 0.015° common alignment error. Compare the nominal model with three adjustments from earlier measurements. The roughness adjustment measures report scatter about local constant motion. The residual adjustment uses differences between adjacent averages of transverse residuals. The minimum adjustment takes the smaller of the two factors. Each factor stays in [1, 4]. Earlier history moves forward with each packet, so sustained interventions can affect later uncertainty estimates.

All estimators finish before scoring uses the injected change. The target for each window is the mean of the injected right and up components in the true local axes over exactly the same packet timestamps. Pre-change samples contribute zeros. The delay control uses zero **spatial** translation because all its discrepancy comes from time. A radial intervention also has zero true transverse change. Full coverage requires containment of all 45 target vectors. A violation of vector containment need not imply a failure of the coarser magnitude bounds.

## Calibration and interpretation

For each timing allowance and scaling method, use the first four development draws to set one empirical radius multiplier. At each of 160 stations take the largest required multiplier over all 45 windows, both unchanged and 200 ms delayed controls, and all five measurement settings. Sort the 160 maxima and take the 153rd smallest. This makes poor performance under one noise condition visible in calibration. No condition label selects a threshold at inference.

Compare that multiplier with the fixed value of four on the next four development draws. These draws use the same five underlying paths. They are a diagnostic split, with no claim of statistical independence, prospective validation or 95% field coverage.

| Output | Reading |
|---|---|
| `fixed_covered`, `tuned_covered` | Stations with all 45 vectors covered at the corresponding multiplier |
| `violations`, `low_failures`, `high_failures` | Counts of uncovered vectors, excessively high lower bounds and excessively low upper bounds at the fixed multiplier |
| `alerts` suffix | Stations with zero outside the region on two consecutive post-onset comparisons |
| `paired` suffix | Same, also requiring no such response on the paired unchanged replay |
| `late_lower_m`, `late_upper_m`, `late_truth_m` | Per-station median magnitude limits at the fixed multiplier and corresponding target magnitude, from five seconds after onset |
| `late_error_m` | Median Euclidean error of the two-component mean before timing adjustment |
| `fixed_delay_s` | Exposure time since intervention at the first qualifying second vote among paired fixed-threshold responses |

Each table row covers 160 stations. Reported percentiles summarize station statistics, not individual packet errors. Separate the coverage cost of narrow bounds from the detection cost of wide ones.

## Reproduction

Run from the project root in the local research environment. The worker can resume an unchanged plan and checks its deadline between blocks.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m airwatch.region_campaign "$r/Region847" --until $until
python -m airwatch.region_report "$r/Region847" --publish "$r/Region847Tables"
```
