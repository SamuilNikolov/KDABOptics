# Could a clock jump alone explain the first alert?

**Allowing for a 600 ms timestamp step plus motion uncertainty cut false alerts from 446 to 14 in 14,400 synthetic controls with a 600 ms step.** The guard retained 6,271 of the original 8,549 supported forward and backward calls. Only 803 of the 28,800 shifted histories gave a supported measurement within 5 m after the guard. This check helps decide when to withhold a claim. It does not correct the distance.

[Counts and errors](metrics/pulse/image_guard.csv) · [Paired differences](metrics/pulse/image_guard_pairs.csv) · [Underlying interval model](IMAGE_BAND.md)

The [control calibration study](IMAGE_DEFENSE.md) compares these fixed margins with six fitted thresholds under the same clock faults.

## Try the clock failure locally

```powershell
python -m airwatch.image_guard_stream --demo -70
python -m airwatch.image_guard_stream --demo -55
python -m airwatch.image_guard_stream --demo 0 --clock-step 0.8
python -m airwatch.image_guard_stream --demo 0 --clock-step 0.9
python -m airwatch.image_guard_stream --demo -100 --clock-step 0.6
```

In the 70 m/s approach, the first command accepts a real −70 m shift and the second withholds a real −55 m shift. With no displacement, an 800 ms clock step produces a −56 m candidate labelled `indeterminate`. At 900 ms, the default guard accepts a false −63 m displacement. In the last example a real −100 m step appears to be −142 m. A positive margin alone cannot establish cause or accurate magnitude.

The reader accepts [local camera and report events](IMAGE_SPARSE.md) on standard input. The first candidate stays visible for inspection, even when withheld. Only `status = discrepancy` counts as an accepted call. A null result means no first candidate. No subsequent candidate can replace the first. The interval and `outside_10m` flag come from the earlier model and do not determine the default guard's decision.

## A bound on the change in measurement time

The [sparse reader](IMAGE_SPARSE.md) first requires motion and camera agreement on the same visual track. At that first candidate the default guard computes

```text
margin (m) = |motion residual| − 10 m − |mean velocity| × 0.6 s − 1.5 × motion error scale
```

The motion residual is signed along the mean velocity vector over the two observed reports. If just the difference between their timestamps changes by B seconds, holding reported position and velocity fixed, this residual changes by at most speed times B. The nominal motion error scale combines a 4.25 m floor, a term proportional to the measurement gap and the assumed 50 ms jitter of each tag. The 1.5 multiplier is a heuristic. This bound applies to the motion term only. A different time can change the selected camera observation too.

The guard requires a strictly positive margin. No simulator labels, clock scenario names, true ages, trajectory IDs or later observations enter this test. Only the simulator constructs the timing perturbations. The other policies compare the original detector, the existing stress interval, separate motion or camera margins, a joint margin and a margin on the robust point estimate.

## The cost of withholding ambiguous alerts

All rows use independent timing seeds 890000–890159, ten existing synthetic test clips and nine delay profiles. Each row has 14,400 controls and 14,400 histories per shift direction. Half of the measurement times are randomly missing in this table. Other reports retain hidden delays, stale positions, variable velocity errors and loss. A reset is a step in the simulated position measurement timestamp. It leaves arrival times untouched.

| Clock | Guard | False controls | Supported forward / backward | Within 5 m forward / backward |
|---|---|---:|---:|---:|
| 50 ms jitter | Original | 12 | 3,926 / 4,041 | 2,148 / 2,255 |
| 50 ms jitter | Padded 600 ms | 1 | 2,812 / 3,028 | 1,714 / 1,821 |
| 600 ms step | Original | 446 | 4,142 / 4,407 | 480 / 527 |
| 600 ms step | Stress interval | 423 | 4,122 / 4,395 | 477 / 526 |
| 600 ms step | Motion 600 ms, no padding | 195 | 3,769 / 3,994 | 442 / 477 |
| 600 ms step | Motion and camera 600 ms, no padding | 92 | 3,310 / 3,434 | 391 / 401 |
| 600 ms step | Padded 600 ms | 14 | 3,218 / 3,412 | 383 / 420 |
| 600 ms step | Padded 900 ms | 2 | 2,231 / 2,474 | 253 / 294 |
| 600 ms step, 100 ms jitter | Original | 848 | 4,116 / 4,344 | 423 / 449 |
| 600 ms step, 100 ms jitter | Padded 600 ms | 86 | 3,192 / 3,396 | 317 / 341 |
| 900 ms step | Padded 600 ms | 1,688 | 2,584 / 2,849 | 246 / 292 |
| 900 ms step | Padded 900 ms | 14 | 2,635 / 2,712 | 196 / 229 |

Support requires the first issued call to be correctly associated, the true and estimated shifts beyond 10 m in the same direction and the paired unshifted control to stay quiet. **Retained** counts only previously supported calls. The padded 600 ms test at a 600 ms step kept 3,024 / 3,247 previously supported calls, lost 1,118 / 1,160 and gained 194 / 165 because the paired controls became quiet. Gains do not indicate new detections. Wrong calls on shifted histories dropped from 90 / 80 to 8 / 1.

The paired change in false controls was −3.00 ± 0.13 percentage points. Supported changes were −6.42 ± 0.23 / −6.91 ± 0.31 points. These are one standard error across ten blocks of 16 timing seeds. Reuse of ten synthetic clips limits inference to these scenes. Error can remain large even on supported calls. With the 600 ms step and matching padded guard, mean absolute errors on supported A320neo calls were 34.58 / 35.39 m.

The additional tables include ±600 ms constant offsets, a 600 ms ramp over four seconds beginning at the first observed post-transition pulse, pointing errors, larger displacements and sparse timestamps. The guard is experimental and does not change the tower.

## Verification with the local archive

```powershell
$r = "Results/Recognition/weather"
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.image_geometry_trials "$r/Cadence836" "$d" --panel guard890000x160 --until $until
python -m airwatch.image_guard_results "$d" "$d/image_guard.csv" "$d/image_guard_pairs.csv"
python -m airwatch.image_guard_stream --check "$d"
python -m airwatch.image_guard_stream --check "$d" --source noisy_reset --policy padded900 --count 2
python -m airwatch.image_guard_stream --check "$d" --source half --count 2
python -m unittest airwatch.test_image_guard
```

On 27 December 2026 UTC, generation ran 07:15:45–07:17:02, evaluation 07:17:15–07:17:30 and sequential checks 07:18:17–07:18:42. The checks replayed 2,160 histories spanning up to 16 simulated seconds each. First calls, release times and acceptance agreed with batch processing. Maximum distance and margin differences were below 0.000001 m. Report p95 ranged from 0.50 to 0.70 ms on the development machine, excluding rendering, detection, image ingestion and I/O.
