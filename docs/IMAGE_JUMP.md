# Can the camera distinguish displacement from an independent clock jump?

Follow-up · [Recalibration versus retraining for larger clock errors](IMAGE_BROAD.md)

**A new network recovered 828 backward shifts within 5 m, compared with 61 for the recalibrated logistic model, out of 10,800 trials.** The network also increased false calls from two to 16 in that scenario. Beyond the trained range, it flagged **1,119 of 10,800 unshifted histories**. This is a failure under larger timing errors. The model remains experimental.

[Plan recorded before evaluation](IMAGE_JUMP_PLAN.md) · [All counts](metrics/pulse/image_jump.csv) · [Paired changes](metrics/pulse/image_jump_pairs.csv) · [Control unions](metrics/pulse/image_jump_controls.csv) · [Frozen network](metrics/pulse/image_jump.json)

## Test setup

Each synthetic history has a clock step at a time drawn uniformly between 2 and 12 s after the beginning of the clip, independently of the aircraft displacement. The sign is random and the magnitude is uniform from 0.2 to 0.9 s, rounded to 10 ms. Half of position measurement timestamps are available on average, with 50 ms jitter. We substituted later pulse times for 3,378 of 68,054 available timestamps in the primary test. The simulated source filter caught all but 34 substitutions and discarded 597 good timestamps. The filter has no clock error indicator.

The camera and reported velocity must agree on the sign of a displacement above 10 m. Each model uses the first qualifying pair. The [same distance estimator](IMAGE_WEIGHT.md) applies to every method, so two methods that accept the same pair produce the same distance. The network uses camera geometry, agreement with integrated velocity, apparent ages, relative timing and margins for a possible 0.9 s step. A 20-unit hidden layer feeds separate outputs for correct direction and for correct direction within 5 m.

## Planned comparison under independent jumps and 5% substitutions

Each direction has 10,800 trials plus 10,800 matched controls. Support requires both optical links to be correct, true and estimated shifts over 10 m in the right direction and a quiet control. Within-5-m results also require an absolute error at most 5 m. Misses remain in the denominator.

| Method | False controls | Supported forward / backward | Within 5 m forward / backward | False histories across eight conditions |
|---|---:|---:|---:|---:|
| [Source-only threshold](IMAGE_QUALITY.md) | 113 | 390 / 481 | 220 / 251 | 292 |
| Same score, recalibrated | 2 | 20 / 120 | 10 / 61 | 3 |
| Fixed time margin | 5 | 728 / 735 | 328 / 337 | 35 |
| Retrained logistic | 2 | 60 / 112 | 33 / 63 | 12 |
| Network, direction | 16 | 1,990 / 1,878 | 809 / 828 | 25 |
| Network, distance | 2 | 542 / 578 | 337 / 377 | 11 |

The direction network gained **7.10 ± 0.27 percentage points backward** (771 gained and four lost) and **7.40 ± 0.31 points forward** compared with the recalibrated score. The control union increased by 0.204 ± 0.053 points. Each history counts once across the eight calibration conditions, even if multiple versions triggered. The source-only threshold admitted 330 of 8,064 calibration histories, versus seven for the distance output and eight for each remaining method. Equal calibration counts did not produce equal false-alarm rates on new timing draws.

The distance output is an exploratory alternative. It delivered 377 precise backward results with two false controls in the primary scenario. It still missed most shifts. Uncertainty is one paired standard error across ten blocks of 12 seeds on the same ten views. These results do not measure generalization to real aircraft.

## Does the model survive a different fault?

| Condition | False, direction / distance | Direction within 5 m forward / backward | Distance within 5 m forward / backward |
|---|---:|---:|---:|
| Substitutions without a clock step | 1 / 1 | 1,106 / 1,064 | 446 / 475 |
| Source sensitivity drops from 99% to 90% | 34 / 2 | 804 / 829 | 336 / 378 |
| Four-second clock ramp | 12 / 2 | 756 / 765 | 334 / 366 |
| 100 ms jitter | 36 / 8 | 641 / 677 | 253 / 287 |
| Step of 0.95–1.65 s | 1,119 / 112 | 468 / 468 | 239 / 251 |

The last four rows keep 5% substitutions and change one feature of the primary test. A large clock step can look like an abrupt spatial shift. More than one in ten controls triggered the direction rule in the last row. A source tag does not certify clock accuracy. Do not interpret a candidate as evidence of the cause of a discrepancy.

### Distance and view limitations

In the primary test, precise forward / backward counts for the direction network were 0 / 0 at 10–25 m, 52 / 51 at 25–45 m, 264 / 294 at 45–65 m and 493 / 483 at 65–120 m, each out of 2,700 per direction. The DA62 views contributed 592 / 680 of 6,480 histories per direction and the A320neo views 217 / 148 of 4,320. Geometry, speed, weather and aircraft appearance vary together here.

## Try the ordered reader

```powershell
python -m airwatch.image_jump_stream --demo -70
python -m airwatch.image_jump_stream --demo 70
python -m airwatch.image_jump_stream --demo -70 --source receipt
```

The idealized crossing gives a −70 m candidate at 6.6 s. Reversing the sign gives no candidate. A receipt timestamp also gives no candidate. Omit the demo to read the [source-labelled local events](IMAGE_QUALITY.md). The score is a signed decision statistic. No probability interpretation is implied.

### Reproduction using the local study inputs

```powershell
$r = "Results/Recognition/weather"
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.image_geometry_trials "$r/Cadence836" "$d" --panel jump897000x120 --until $until
python -m airwatch.image_jump "$d" "$d/image_jump.json"
python -m airwatch.image_jump_results "$d" "$d/image_jump.csv" "$d/image_jump_pairs.csv" "$d/image_jump_controls.csv" --model "$d/image_jump.json"
python -m airwatch.image_jump_stream --check "$d" --count 6
python -m airwatch.image_jump_stream --check "$d" --method recalibrated --channel degraded --count 2
python -m airwatch.image_jump_stream --check "$d" --method distance --channel large --count 2
python -m unittest airwatch.test_image_jump
```

Fitting used 54,926 eligible pairs from training views, with 41,425 negatives for the distance target. Clips lasted up to 16 simulated seconds. On 27 December 2026 UTC, generation for seeds 897000–897119 ran 08:11:07–08:12:01, fitting and calibration overlapped 08:11:58–08:12:04, evaluation ran 08:12:18–08:12:28 and sequential verification 08:12:49–08:13:23. Across 2,700 histories and 33,762 reports the sequential and batch decisions and release times agreed. Distance differences were below 0.000001 m. The p95 per report was 0.71–1.36 ms in the three local checks, excluding acquisition, image processing and I/O.
