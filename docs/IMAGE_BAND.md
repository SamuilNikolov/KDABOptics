# How uncertain is the displacement at the first alert?

A nominal 90% interval captured **91.66%** of the reported discrepancies when about half of the position timestamps were available with 50 ms jitter. With an abrupt 300 ms clock error, coverage fell to **51.25%**. Calibrating for timing faults brought it back to **89.11%**, at the cost of increasing the mean interval radius from 13.38 to 24.51 m. A larger clock error defeated both calibrations.

The paired gain was 37.87 ± 0.71 percentage points (one standard error), covering 3,113 more of the same 8,221 alerts. These are empirical results on synthetic first alerts. They provide no field coverage guarantee. A clock error can move both the camera match and the velocity comparison in the same direction. Agreement alone cannot establish a navigation fault.

[Interval results](metrics/pulse/image_band.csv) · [Calibration](metrics/pulse/image_band.json) · [Point estimates](IMAGE_WEIGHT.md)

The [clock jump experiment](IMAGE_GUARD.md) evaluates when to withhold the first call after a possible timing error.

## Example

```powershell
python -m airwatch.image_band_stream --demo -70
python -m airwatch.image_band_stream --demo 0
```

The offline demo reports −70 m at 7.6 s with an interval from −89.89 to −50.11 m. The control stays quiet. Omit the demo to supply the [same local report and frame events](IMAGE_SPARSE.md). The reader adds `low_m`, `high_m` and `outside_10m` to the first alert. The last flag means the entire interval lies beyond ±10 m on one side of zero. It is not a cause classification. The default uses the learned scale with stress calibration. No tower settings change.

## Results on fresh timing draws

Each condition has 14,400 forward, 14,400 backward and 14,400 unshifted histories. The alert count includes all first calls across these arms, including false controls. Coverage requires both a verified visual track on the retained pair and the actual signed displacement inside the interval. A missed detection cannot contribute an interval. Coverage is conditional on an alert and cannot be read as detection recall.

| Timestamp condition | Alerts | False controls | Normal coverage | Stress coverage | Stress mean radius |
|---|---:|---:|---:|---:|---:|
| All, 50 ms jitter | 12,107 | 2 | 93.12% | 99.19% | 21.46 m |
| About half available | 7,948 | 4 | 91.66% | 98.97% | 24.02 m |
| 25% missing and 2 s outage | 8,423 | 2 | 92.84% | 99.34% | 25.19 m |
| About one in four available | 3,276 | 2 | 89.77% | 98.57% | 25.42 m |
| One 4 s outage | 5,837 | 2 | 91.64% | 98.99% | 24.46 m |
| Half, 100 ms jitter | 8,351 | 8 | 83.24% | 97.89% | 25.02 m |
| Half, ±300 ms step | 8,221 | 9 | 51.25% | 89.11% | 24.51 m |
| Half, ±600 ms step | 9,356 | 419 | 23.85% | 41.61% | 25.39 m |

All rows use the same protected logistic detector and robust estimate. The last row doubles the largest calibrated clock step. Even requiring the entire stress interval to be beyond 10 m would retain **400 of 419 false controls**. Treat a clock reset as a reason to check the timing source independently. Simply widening the interval is inadequate.

Two additional tests use half the timestamps with 50 ms jitter. Scaling the displacement vectors by 1.5 produced 90.86% normal and 98.12% stress coverage. Adding a constant ±0.05° bearing yaw per clip and seed produced 90.74% and 98.69%. These are simulated perturbations on existing detections.

## Calibration and limits

We fit a ridge regression to log(1 + absolute error) on 17,023 verified calls from the fit panel. Inputs include the two-report motion and optical evidence, their disagreement and the prior residual. Each interval is centred on the same alert estimate. The two alternative scale rules use a constant or a function of disagreement alone. Under the 300 ms step the stress coverage was 87.05% with constant scale, 88.63% with disagreement and 89.11% with the learned scale. Their respective mean radii were 23.57, 24.20 and 24.51 m.

For each scale, calibration takes the order statistic at rank `ceil(0.90 × (n + 1))` of absolute error divided by scale, counting unverified alerts as infinite errors. Normal calibration uses the largest multiplier across complete, half-available and random loss plus outage conditions. Stress calibration also includes 100 ms jitter and 300 ms clock steps. Inference never selects a multiplier based on the true fault. Different seeds are used for fit, calibration and evaluation. Calibration uses the training camera views and the same calibration panel used for earlier decision thresholds. Repeated scenes and related scenarios are dependent. Ten blocks of 16 timing seeds estimate timing variability on the ten evaluation clips.

## Reproduction with local synthetic input

```powershell
$r = "Results/Recognition/weather"
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.image_geometry_trials "$r/Cadence836" "$d" --panel band889000x160 --until $until
python -m airwatch.image_band "$d" "$d/image_band.json"
python -m airwatch.image_band_results "$d" "$d/image_band.csv" --model "$d/image_band.json"
python -m airwatch.image_band_stream --check "$d"
python -m airwatch.image_band_stream --check "$d" --source reset --count 2
python -m airwatch.image_band_stream --check "$d" --source yaw --policy normal --count 2
python -m unittest airwatch.test_image_band
```

On 27 December 2026 UTC, generation ran 07:10:10–07:11:18 with fitting 07:11:05–07:11:12. Initial evaluation took nine wall seconds 07:11:42–07:11:51. A second run through 07:15:08 reproduced the coefficients and all original cells and added paired coverage changes. Demos and sequential checks ran 07:12:29–07:12:53 on 2,160 histories of up to 16 simulated seconds. Decisions, release times, interval radii and estimates agreed with the batch evaluation to within 0.000001 m for distance values. Report processing p95 was 0.42–0.43 ms without rendering, detection, image ingestion or I/O.
