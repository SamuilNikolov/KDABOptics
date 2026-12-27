# Can we recover from larger clock errors?

Follow-up · [Repeat the threshold calibration 2,000 times](IMAGE_STABILITY.md)

**On 10,800 unshifted histories with 0.95–1.65 s clock steps, the old network gave 1,054 false calls. Raising its threshold cut that to four. Retraining gave nine and recovered many more backward shifts.** Even with retraining, only 269 of 10,800 backward displacements were identified and measured within 5 m. This trade-off matters more than a high accuracy rate computed only on the few accepted answers.

[Predeclared comparison](IMAGE_BROAD_PLAN.md) · [All counts](metrics/pulse/image_broad.csv) · [Paired changes](metrics/pulse/image_broad_pairs.csv) · [Control unions](metrics/pulse/image_broad_controls.csv) · [Model](metrics/pulse/image_broad.json)

## The large-step comparison

This repeats the [independent clock study](IMAGE_JUMP.md) on new timing draws. Each history has an independently timed clock step of random sign at 2–12 seconds. Of 67,314 available timestamps, 3,367 describe a later pulse. A simulated quality flag misses 30 substitutions and rejects 666 good times. The estimator sees accepted timestamps, relative timing, camera bearings, reported positions and velocity. Neither the time nor the size of the step is supplied to it.

Both the recalibrated and retrained direction rules admitted eight false histories among 8,064 calibration controls across twelve conditions. The original unmodified rule admitted 627. The retrained network keeps the architecture and features, including the old 0.9 s margin features. It sees a broader training distribution. The separate fixed rule allows a 1.65 s error in both optical and motion evidence before applying a calibrated cutoff.

| Method | False controls | Supported forward / backward | Within 5 m forward / backward | Any false in twelve conditions |
|---|---:|---:|---:|---:|
| Original direction rule | 1,054 | 1,574 / 1,362 | 438 / 457 | 1,075 |
| Original direction, recalibrated | 4 | 525 / 66 | 184 / 32 | 4 |
| Original distance, recalibrated | 2 | 57 / 32 | 40 / 25 | 2 |
| Fixed 1.65 s margin | 1 | 93 / 84 | 31 / 31 | 21 |
| Retrained direction | 9 | 694 / 727 | 241 / 269 | 13 |
| Retrained distance | 4 | 120 / 142 | 83 / 101 | 4 |

Every direction and control column has 10,800 histories. Support requires a silent paired control, both camera links verified, and actual and estimated shifts exceeding 10 m in the expected direction. The within-5-m counts include misses in the denominator. Control unions count each history at most once. The two outputs from each network prioritize different targets but are evaluated identically.

**Primary outcome.** Retraining the direction rule gained 240 precise backward answers and lost three relative to recalibration alone. That is **+2.19 ± 0.17 percentage points**. The forward gain was +0.53 ± 0.15 points. The false-control union increased by 0.083 ± 0.047 points. These are paired standard errors over ten groups of 12 timing seeds. The same synthetic views repeat, and these errors do not cover recalibration on another sample.

## Where the gain came from

| Displacement range | Trials per direction | Recalibrated within 5 m | Retrained within 5 m |
|---|---:|---:|---:|
| 10–25 m | 2,700 | 0 / 0 | 0 / 0 |
| 25–45 m | 2,700 | 0 / 0 | 1 / 1 |
| 45–65 m | 2,700 | 50 / 20 | 37 / 47 |
| 65–120 m | 2,700 | 134 / 12 | 203 / 221 |

The entries are forward / backward counts. Of the 269 precise backward answers after retraining, 248 came from 6,480 DA62 histories and 21 from 4,320 A320neo histories. These ten views differ in geometry and motion. This is not an isolated test of airframe identity.

## Transfer and cost of caution

| Timing | Original false / precise backward | Recalibrated false / precise backward | Retrained false / precise backward |
|---|---:|---:|---:|
| Clean, no clock jump | 0 / 1,084 | 0 / 72 | 0 / 441 |
| 0.2–0.9 s step | 7 / 770 | 0 / 64 | 1 / 336 |
| 0.95–1.65 s step lasting three seconds | 948 / 537 | 4 / 45 | 8 / 270 |
| 1.70–2.40 s step | 2,326 / 234 | 12 / 22 | 71 / 180 |

All rows except clean include 5% pulse substitutions. The price of accommodating large clock errors was a loss of 643 precise backward results on clean inputs versus the original model. Going beyond the new range again exposed false alarms. These are candidate discrepancies in simulation. The timing data alone cannot establish why they occurred. No ingest or tower defaults changed.

## Local replay and reproduction

```powershell
python -m airwatch.image_jump_stream --demo -70
python -m airwatch.image_jump_stream --demo -70 --broad
```

The same idealized crossing gives a −70 m candidate with the earlier rule and no candidate with the broader one. A withheld answer cannot rule out a shift. The same [local source labels](IMAGE_QUALITY.md) apply to both.

```powershell
$r = "Results/Recognition/weather"
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.image_geometry_trials "$r/Cadence836" "$d" --panel broad898000x120 --until $until
python -m airwatch.image_broad "$d" "$d/image_broad.json"
python -m airwatch.image_jump_results "$d" "$d/image_broad.csv" "$d/image_broad_pairs.csv" "$d/image_broad_controls.csv" --broad --model "$d/image_broad.json"
python -m airwatch.image_jump_stream --broad --check "$d" --count 6 --channel large
python -m airwatch.image_jump_stream --broad --check "$d" --method recalibrated --channel return --count 2
python -m airwatch.image_jump_stream --broad --check "$d" --method distance --channel outside --count 2
python -m unittest airwatch.test_image_broad airwatch.test_image_jump airwatch.test_image_quality
```

Fitting used 93,780 pairs on the training views including 73,361 negatives for the distance target. Each simulated history lasted up to 16 s. On 27 December 2026 UTC, generation of timing seeds 898000–898119 ran 08:16:01–08:16:53. Fitting and calibration overlapped at 08:16:50–08:16:58. Scoring ran 08:17:16–08:17:25. Final ordered checks ran 08:18:58–08:19:29. Decisions and release times agreed across 2,700 histories and 33,609 reports. Maximum distance differences were under 0.000001 m. The local p95 was 0.59–0.64 ms per report excluding rendering, image analysis and I/O.
