# Why one shift direction is easier to see

**On the 55-recording Guarded replay, a 25 m forward shift was identified in 7,257 of 7,812 usable histories. A 25 m backward shift was identified in 3,955.** The signed error at zero averaged +2.59 m. Correcting the camera's position with simulator truth reduced that average to +0.19 m. Correcting timestamp noise while keeping the same timing allowance left it at +2.62 m.

These are diagnostic measurements on nine simulated passages. The 14,080 scheduled histories per profile use 256 repeated radio draws on each recording. Guarded lacked a supported comparison on 6,268. The unshifted control produced 7,750 inside decisions, 62 unresolved and no directional calls. A positive result here means the radio position appears farther along the runway axis.

[All 176 groups](metrics/directional_error.csv) · [Error accounting](../airwatch/directional_error.py) · [Matched experiment](../airwatch/bias_study.py) · [Original cameras and skies](WEATHER_RESULTS.md)

## Same observations, different error terms

The same Guarded histories contribute to every row. Mean absolute error (MAE) refers to the midpoint under zero imposed shift. Forward and backward columns count correct directions at the original 20 m decision boundary. Both interval endpoints must support the direction.

| Analysis | Mean signed error | MAE | False at zero | −25 m | +25 m | −40 m | +40 m |
|---|---:|---:|---:|---:|---:|---:|---:|
| Original | +2.59 m | 3.34 m | 0 | 3,955 | 7,257 | 7,750 | 7,812 |
| Subtract camera position error term | +0.19 m | 2.07 m | 0 | 5,852 | 6,069 | 7,812 | 7,812 |
| Subtract optical speed error term | +2.48 m | 3.27 m | 0 | 3,972 | 7,210 | 7,773 | 7,811 |
| Subtract report position noise | +2.50 m | 2.72 m | 0 | 4,897 | 7,567 | 7,779 | 7,812 |
| Subtract clock reading error | +2.62 m | 3.29 m | 0 | 3,962 | 7,313 | 7,754 | 7,812 |
| Exact clocks with zero timing width | +2.62 m | 3.29 m | 3 | 6,347 | 7,737 | 7,809 | 7,812 |
| Offset learned from separate aircraft | +1.03 m | 2.80 m | 0 | 5,250 | 6,522 | 7,782 | 7,812 |

The subtractions and exact clocks use hidden testbed truth for diagnosis only. Each subtraction modifies a single packet term before recomputing the medians. Their effects need not add. The original clock readings were already within ±20 ms for exposure and ±50 ms for report age. This comparison says little about an [unreliable processing timestamp](PACED_CLOCKS.md) or a [shared clock bias](IRREGULAR_CLOCKS.md).

A tighter interval can make decisions worse inside the band. A +15 m displacement falls below the 20 m threshold. It triggered a forward call 510 times with the original rule and 1,465 times when timing uncertainty collapsed to zero. These counts are separate from the unshifted controls. Timing bounds alone omit optical and radio position uncertainty.

## Which observations matter?

The [stereo reference-point experiment](IMAGE_REFERENCE.md) changes the two camera measurements before triangulation and checks the resulting displacement against the same histories.

The two simulated B739 passages contributed 1,217 usable Guarded histories. The signed bias was +7.66 m, and only 37 supported a −25 m call. Removing the optical position term moved the signed bias to +0.68 m and the backward count to 635. The smaller aircraft had weaker biases. This study cannot disentangle camera composition, aspect, path and airframe. The original Silhouette profile had 3,842 usable histories with +4.86 m bias and 5.25 m MAE. The two profiles have different coverage.

The learned correction uses other simulated zero-shift recordings. Hold out an entire aircraft seed, including all passages, weather variants and camera placements, and the evaluation half of the 256 draw indices across all training sources. Within each profile, take medians by recording, then passage, then aircraft seed, then across the four remaining seeds. Subtract the resulting scalar from both endpoints. This requires external clean calibration data. The test flight supplies no fitted offset. There are 20 folds across profiles, seeds and draw halves. Held-out and training draws still come from the same simulation design.

Guarded offsets were 1.33–1.75 m. They improved the weaker −25 m direction by 1,295 histories while losing 735 in the other direction. The B739 subset still had a +6.21 m bias. The study is exploratory and no production calibration changed.

## Reproduce and extend

```powershell
python -B -m airwatch.bias_study Results/grid.sqlite Results/Matched.sqlite Results/Weather.sqlite Results/signed-errors.sqlite Results/directional_error.csv
python -B -m airwatch.check_directional
python -B -m unittest airwatch.test_directional_error
```

Use the original paired-model and new-weather databases referenced by the crossed [weather grid](WEATHER_LAYOUT.md), in that order. Input digests, recording identity and original intervals are checked before the new comparison. The local version 1 database stores 281,600 packet opportunities, 112,894 usable packets, 225,280 method rows and 20 offset fits. No raw observations are published.

- Link `recordings` to the source by cohort and take ID. Within this database join `terms` by recording ID, draw and packet. Join `estimates` by recording ID and draw. Preserve early and late support, method and failure status. The two detectors share source imagery. Repeated skies, views, histories and offsets reuse passages.
- At each usable packet the zero-control center is reported station minus optical station plus optical velocity times the measured time difference. `position_m` is negative optical station error. `speed_m` is velocity error times the true elapsed time. `report_m` projects report noise onto the runway. `clock_m` is optical velocity times elapsed-time error. `motion_m` retains the remainder, including trajectory curvature and numerical differentiation. All are signed meters.
- Keep the ±70 ms timing allowance times measured speed for all single-term removals. A separate exact-time counterfactual removes the clock error and the timing allowance. Require at least three pairs in each window. Summarize the median lower and upper endpoints in the late window. Add each full-pass shift algebraically after estimation. Neither the sign nor the magnitude of the shift enters the optical tracker.
- Public means weight usable histories. Aggregations by aircraft and by weather overlap. The number of supported passages is a distinct count, so summing it across skies duplicates paths.
