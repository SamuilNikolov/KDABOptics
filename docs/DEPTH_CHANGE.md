# Does an earlier link fix depth bias?

[Components863](SPAN_COMPONENTS.md) had a median +88 m signed horizontal depth error on unchanged reports. A reported distance can be wrong even when the aircraft remains on exactly the same line of sight. A second comparison asks how much the earlier optical history can remove, and what happens if that history already contains an offset.

## Measurement

```powershell
$r = "Results/Recognition/weather"
python -m airwatch.depth_change --events "$r/AxisExample852/events.jsonl" --id S04
```

Use synchronized ellipsoid coordinates, a calibrated fixed camera, frontal span measurements, one continuous link and 5 Hz reports. The rolling stream keeps 65 consecutive two-second bearing fits spanning 12.8 ± 0.1 s. Adjacent reports must be 100 to 300 ms apart. A link interruption, missing fit, epoch change or eye shift above 1 cm clears support. Each of the first and last 21 positions must provide at least 17 span measurements over 3.4 s or longer with gaps no greater than 650 ms. A successful decision needs a further second of exposures and the arrival hold. Both windows are fixed. The code does not search for an onset.

For each window, let X be mean optical horizontal distance (measured span range times horizontal bearing norm). Let Y be mean reported position projected along the measured azimuth, relative to the camera. Write D = Y − X. The output is D late − k D early, in metres, positive away from the eye.

| Method | k | Interpretation |
|---|---:|---|
| Absolute | 0 | Late offset, requiring the same history for comparison |
| Difference | 1 | Change after removing a constant additive depth bias |
| Ratio | X late / X early | Late residual after removing a constant proportional scale bias |

The camera measurements and weights are independent of the reported coordinates. The two anchored residuals also depend on **earlier reports**. They cannot establish where the aircraft was before the change. For example, a persistent +150 m report offset cancels in the difference. It leaves 150 (1 − k) m in the ratio, which can falsely suggest a change.

Intervals include three modeled standard deviations of the weighted mean report noise, using 3 m per axis with correlation 0.9 per 200 ms and the full covariance between windows. A time allowance B adds 100 B (1 + k) metres, allowing different signs in each window at up to 100 m/s. A fractional allowance f adds f times late X. This bounds the **remaining optical bias in this contrast**, including angular projection and exposure timing. It does not follow from a bound of f on each sample's range. Neither the earlier reports nor an uncertainty setting are certified. These overlapping sensitivity intervals are not calibrated confidence intervals.

The local S04 replay matched all 80 CLI rows and returned five estimates. Its 4–12 s spatial change crosses the comparison windows. Even the sign of the apparent depth differed by method. This clip tests replay behavior, not the fixed-onset experiment.

## Paired development protocol

Depth868 and Depth869 reuse the 24 weather recordings and 80 Diamond render/analyzer variants in Components863/864. At report index 73, the early window covers roughly 1.84–5.84 s, the late window 10.64–14.64 s. Changes start at 7 s. The early fits finish before onset and the last 2.5 s of span history supporting each late observation begin after it. All three methods share identical sample indices. Six shared cases must reproduce the original six-second endpoint status and span result exactly.

Signed changes of 50, 150 and 500 m follow the horizontal azimuth. Tests also pair a 150 m change with 200 ms delay, 25 m sideways or 10 m up, and an existing 150 m depth error. Each matched control retains the other disturbance. Correct signs require a verified silent counterpart. Score the persistent offset as a real absolute error for the absolute method and a zero change for the two anchored methods. A change after an existing offset is scored against the 150 m increment for both anchored methods and 300 m total for absolute. The matched absolute control then already contains a real discrepancy, so paired silence is inappropriate for that one absolute comparison.

Simulator truth is used after inference to check track identity over the full support, including width history, and compute the optical contrast with exact synchronized positions. Failed links, uncertain references and missing measurements remain in the opportunity count. Report draws, overlapping trajectories and repeated appearances are dependent. No new field data or blind split enters this analysis.

```powershell
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m airwatch.depth_change_campaign cadence "$r" "$r/Depth868" --until $until
python -m airwatch.depth_change_campaign native "$r" "$r/Depth869" --until $until
python -m unittest airwatch.test_depth_change
```

After each complete run use a new export directory. The independent checker reads the archived tables in this repository.

```powershell
python -m airwatch.depth_change_report cadence "$r" "$r/Depth868" --publish "$r/Depth868Tables"
python -m airwatch.depth_change_report native "$r" "$r/Depth869" --publish "$r/Depth869Tables"
python -m airwatch.check_depth_change cadence
python -m airwatch.check_depth_change native
```

## Depth868 results

[3,456 synthetic recording windows](metrics/depth_868/summary.csv) provided 288 opportunities per condition. The comparison below uses the ±250 ms clock allowance. The error column is the median absolute error on the 205 verified unchanged windows. False signs also refer to those 205. Paired counts retain all 288 opportunities.

| Method | Error | False signs at 10% | False signs at 20% | 150 m paired at 20% | 500 m paired at 20% |
|---|---:|---:|---:|---:|---:|
| Absolute | 103.38 m | 40 | 0 | 49 | 148 |
| Difference | 88.13 m | 26 | 0 | 33 | 124 |
| Ratio | 85.65 m | 31 | 0 | 45 | 136 |

Earlier measurements reduced median error on unchanged controls but did not improve the paired count at the wider allowance. At 20% **none** of the paired 150 m detections measured the magnitude within 25 m. All 205 verified unchanged windows met the 20% optical assumption for every method. The same clips serve as development inputs throughout.

A persistent 150 m error also exposes the distinction between level and change. At 10%, difference and ratio produced 26 and 43 false change signs among 199 verified histories. At 20% neither signaled a change, as desired, even though a discrepancy was present the entire time. Do not treat silence from an anchored estimator as agreement on absolute depth.

## Depth869 results

[11,520 synthetic Diamond windows](metrics/depth_869/summary.csv) repeat four flight paths with changes in appearance and processing. Within a row all three estimators used identical support. Median absolute errors below refer to unchanged reports. Each row has 240 opportunities per condition.

| Input | Verified unchanged | Absolute error | Difference error | Ratio error |
|---|---:|---:|---:|---:|
| 720p guarded | 124 | 102.22 m | 151.51 m | 137.38 m |
| 720p rank | 112 | 61.93 m | 83.12 m | 76.23 m |
| 1080p guarded | 127 | 70.27 m | 114.78 m | 102.38 m |
| 1080p rank | 70 | 13.63 m | 51.79 m | 43.47 m |

The earlier history made the median error worse in each row. With a 10% allowance and ±250 ms clock budget, 720p guarded gave zero false absolute signs on unchanged reports, versus 24 false difference and 23 false ratio signs. A stable optical scale over this interval cannot be assumed.

At 1080p, the absolute method under those allowances provided 72 paired 150 m detections on guarded and 49 on rank. Of these, zero guarded and 41 rank estimates were within 25 m of the actual change. That leaves only **41/240** accurate and paired rank detections, even though the error on many verified estimates looks promising. The recordings do not support adopting a universal early correction or treating a signed alert as a precise distance.
