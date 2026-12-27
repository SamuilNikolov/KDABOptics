# Estimating how far the reported position moved

**Changing the distance estimate at the same alert reduced large errors.** When roughly half the position timestamps were missing, the forward 95th percentile of absolute error fell from 38.58 to 17.19 m and the backward value from 36.24 to 18.08 m. The number within 5 m rose only slightly, from 4,508 to 4,552 across 28,800 shifted histories. These results use the protected logistic detector and a new robust weighting rule.

[All estimates and paired changes](metrics/pulse/image_weight.csv) · [Fitted coefficients](metrics/pulse/image_weight.json) · [Reader and timestamp assumptions](IMAGE_SPARSE.md)

The [interval follow-up](IMAGE_BAND.md) tests whether a range around the same estimate still covers the displacement when the clock jumps.

## How to try it

```powershell
python -m airwatch.image_weight_stream --demo -70
python -m airwatch.image_weight_stream --demo 0
python -m airwatch.image_weight_stream --demo 70 --estimate original
```

The CLI accepts the same ordered local events as the sparse reader. Its defaults are `--method logistic --estimate robust`. The previous readers and tower defaults are unchanged. Missing time tags are skipped and no external traffic is generated. With perfect agreement between motion and camera in the demo, the distance is unchanged.

## What the two estimates measure

The motion residual measures the **change** in discrepancy between two timestamped reports. It works especially well for an abrupt shift that starts between those reports. The camera bearing gives an estimate of the **current** offset. At a shallow viewing angle, small bearing errors can cause large distance errors. For a slow drift, the motion residual may miss much of the accumulated displacement.

Each rule uses the same two reports, track matches and first alert. The two learned rules use a logistic function of 18 observable features to set a camera weight between zero and one. The remaining weight goes to the motion residual. The result cannot leave the interval between the two estimates. No shift label, absolute time, actor ID or weather label enters the weighting rule. All methods, including the individual sensor estimates, still need camera and motion agreement to trigger.

| Distance estimate | Mean absolute error (m) | 95th percentile (m) | Within 5 m |
|---|---:|---:|---:|
| Original variance weighting | 8.67 / 8.36 | 38.58 / 36.24 | 2,193 / 2,315 |
| Motion | 9.55 / 9.10 | 45.25 / 42.05 | 2,192 / 2,318 |
| Camera | 18.01 / 17.54 | 46.39 / 45.35 | 719 / 816 |
| Equal weights | 10.78 / 10.70 | 29.69 / 30.05 | 1,280 / 1,332 |
| Remove estimated shared timing variance | 8.70 / 8.40 | 38.96 / 36.68 | 2,206 / 2,323 |
| Robust loss | 6.08 / 6.03 | 17.19 / 18.08 | 2,221 / 2,331 |
| Smooth 5 m tolerance loss | 6.24 / 6.05 | 18.76 / 17.97 | 2,257 / 2,362 |

Forward / backward results are paired on the same half-available timestamp histories. Mean and percentile errors use only the 4,005 / 4,127 supported first alerts. Every method gave two false controls in 14,400 and the same decisions, times and directions. Counts within 5 m use 14,400 histories per direction, including misses. The robust rule lowered mean error by 2.59 ± 0.25 / 2.33 ± 0.21 m. Gains within 5 m were +0.19 ± 0.11 / +0.11 ± 0.12 percentage points. The tolerance fit gained +0.44 ± 0.11 / +0.33 ± 0.16 points. Uncertainty is one paired standard error from ten blocks of 16 timing seeds.

## Where the improvement holds

| Timing condition | False controls | Original mean error (m) | Robust mean error (m) |
|---|---:|---:|---:|
| Complete, 50 ms jitter | 1 | 6.88 / 6.97 | 5.21 / 5.33 |
| 25% missing and 2 s outage | 7 | 8.45 / 8.65 | 5.86 / 6.13 |
| About one in four available | 0 | 10.71 / 10.71 | 6.75 / 6.85 |
| 4 s outage | 0 | 12.59 / 12.08 | 6.47 / 6.35 |
| Half, 100 ms jitter | 5 | 12.10 / 11.18 | 8.10 / 7.96 |
| Half, ±300 ms clock step | 4 | 15.40 / 15.08 | 13.06 / 12.91 |

On the five-second gradual shifts with complete timestamps, robust weighting cut 31.63 / 32.31 m mean error to 13.58 / 13.83 m. Just 79 / 87 of 1,600 gradual trials per direction fell within 5 m. An abrupt clock error can still look like motion along the track.

**The result depends on the detector.** With the strict motion gate on complete timestamps, robust weighting changed mean error by −0.05 / +0.05 m and lost 0.61 / 1.10 percentage points within 5 m. Retain the original estimate for that gate. The synthetic panel reuses the same ten held-out clips. Timing resampling cannot establish field accuracy.

## Training and verification

Fit examples are 33,628 verified, directionally consistent pairs with actual displacements over 10 m from the training clips, including repeated scenarios on the same underlying reports. The objectives use a smooth absolute error with 4 m scale, then a smooth penalty around 5 m with a small absolute error component. Both use full-batch optimization. The shared-variance baseline subtracts the approximate variance of speed times current timestamp error from both variance terms, with a 1 m² floor.

Use the existing local training tapes and synthetic camera cache. Evaluation seeds 888000–888159 and the random tag omissions are separate from training. The two exported regression vectors contain 19 coefficients each, including the intercept. No images or per-track observations are published.

```powershell
$r = "Results/Recognition/weather"
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.image_geometry_trials "$r/Cadence836" "$d" --panel weight888000x160 --until $until
python -m airwatch.image_weight "$d" "$d/image_weight.json"
python -m airwatch.image_weight_results "$d" "$d/image_weight.csv" --model "$d/image_weight.json"
python -m airwatch.image_weight_stream --check "$d"
python -m airwatch.image_weight_stream --check "$d" --estimate tolerance --method strict --source burst --count 2
python -m airwatch.image_weight_stream --check "$d" --source jump --count 2
python -m unittest airwatch.test_image_weight
```

On 27 December 2026 UTC, generation ran 07:05:20–07:06:28 and fitting overlapped at 07:06:17–07:06:21. Evaluation took eight wall seconds 07:06:49–07:06:57. Sequential checks ran 07:07:43–07:08:05 on 2,160 histories of up to 16 simulated seconds each. All first decisions and release times agreed with batch evaluation. Maximum distance difference was below 0.000001 m. Report processing p95 ranged from 0.41 to 0.42 ms locally, excluding camera ingestion, rendering, detector inference and I/O.
