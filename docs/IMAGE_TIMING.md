# Can the camera check tolerate mixed timestamp sources?

Follow-up study · [Recheck the same displacement at the next report](IMAGE_CONFIRM.md)

**The learned timing screen rejected most false alerts, but it missed most backward shifts too.** When 5% of available position times were replaced with later pulse times, false calls fell from 1,113 to 1 in 14,400 controls. The screen supported 1,991 forward and 568 backward shifts, down from 2,471 and 2,446 in 14,400 trials per direction.

This is a stress test of a feed with unknown timestamp sources. Use [explicit source labels](IMAGE_PROXY.md) where they are reliable. This experiment changes no tower or ingest defaults.

[Results by direction and scenario](metrics/pulse/image_timing.csv) · [Paired changes](metrics/pulse/image_timing_pairs.csv) · [Model and cutoffs](metrics/pulse/image_timing.json)

## Why direction matters

A position timestamp taken after the actual measurement can make a moving aircraft appear behind the expected position. This is also the signature of a real backward displacement. The new screen sees the reported timing differences and the signed optical and motion evidence. It has no independent measurement of the actual delay. Calling fewer candidates can reduce false alarms without solving the underlying ambiguity.

### Same synthetic reports with 5% pulse substitution

Each row has the same first candidates from the [camera and motion detector](IMAGE_WEIGHT.md), using two timestamped reports and their original optical matches. Only the acceptance decision changes. Missing timestamps are skipped. Half the timestamps are available on average, with 50 ms jitter and 10 ms rounding.

| Screen | False controls | Supported forward / backward | Within 5 m forward / backward |
|---|---:|---:|---:|
| Previous clock screen | 1,113 | 2,471 / 2,446 | 1,274 / 1,344 |
| Motion and geometry logistic | 1 | 18 / 36 | 10 / 21 |
| Relative timing and sign logistic | 0 | 684 / 202 | 361 / 82 |
| All features logistic | 0 | 994 / 171 | 541 / 82 |
| Network, direction | 1 | 1,991 / 568 | 1,099 / 361 |
| Network, distance within 10 m | 0 | 271 / 132 | 186 / 103 |
| Network, direction with wider budget | 3 | 2,533 / 1,197 | 1,345 / 729 |

The strict network changed the false control rate by −7.72 ± 0.23 percentage points, forward support by −3.33 ± 0.20 and backward support by −13.04 ± 0.28 compared with the [previous screen](IMAGE_DEFENSE.md). Uncertainty is one paired standard error from ten blocks of 16 seeds. Every timing draw uses the same ten synthetic evaluation views. No field error rate follows from this comparison.

Support requires correct track association, a first call and actual shift exceeding 10 m in the correct direction, and a quiet paired control. The within-5-m counts also require an absolute error of at most 5 m and include misses in the denominator. The two network outputs are trained against different targets. Both are evaluated with the same 5 m criterion.

### Where the strict network fails

| Position timestamps | False controls | Supported forward / backward | Within 5 m forward / backward |
|---|---:|---:|---:|
| No substitutions | 0 | 2,063 / 621 | 1,193 / 398 |
| API time substituted on 5% | 0 | 1,976 / 561 | 1,093 / 360 |
| Three-second pulse substitution | 1 | 1,731 / 369 | 663 / 192 |
| Every timestamp moved 30% toward pulse time | 22 | 1,719 / 590 | 804 / 194 |
| Every timestamp replaced by pulse time | 5 | 543 / 100 | 197 / 0 |
| 600 ms clock step with 100 ms jitter | 8 | 2,051 / 485 | 223 / 53 |
| 900 ms clock step | 43 | 1,985 / 424 | 218 / 70 |

Even without substitutions the previous screen supported 2,539 / 2,641 with zero false controls. The stronger screen incurs a substantial cost on clean inputs. When every time was replaced, no backward call measured the distance within 5 m. The narrow screen is unsuitable as a general replacement for a documented measurement timestamp.

## Replay and model design

```powershell
python -m airwatch.image_timing_stream --demo -100
python -m airwatch.image_timing_stream --demo 0 --clock-step 0.9
python -m airwatch.image_timing_stream --demo 0
```

The first two examples return `indeterminate`, one for a real backward shift and one for a timing error alone. The last has no candidate. Omit the demo to read [ordered local events](IMAGE_SPARSE.md). The `score_margin` is relative to a fitted threshold. It is neither a distance nor a probability. The first candidate remains visible for inspection. No later report can promote a rejected result.

Three ridge logistic models and a 20-unit tanh network use only evidence available at the candidate release. Added inputs include relative position age at API time, delivery delay, report spacing, changes in apparent age and estimated direction. All comparisons require optical corroboration upstream. No absolute time, clip name, aircraft ID, quality flag or hidden latency enters these screens. The network shares its hidden layer between correct direction and correct direction within 10 m.

Training used 25,159 candidates including 6,317 negatives. Calibration used 8,064 control histories on the training views with disjoint timing seeds. Each history contributes its highest score across clean timing, 5% substitutions, a three-second substitution, a permanent source switch and 600 ms clock jumps with either 50 or 100 ms jitter. Strict and wide thresholds let through 8 and 40 calibration controls respectively. The earlier screen used a different set of clock conditions. Comparisons between the newly fitted methods use identical calibration exposures.

### Reproduce with local inputs

```powershell
$r = "Results/Recognition/weather"
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.image_geometry_trials "$r/Cadence836" "$d" --panel timing893000x160 --until $until
python -m airwatch.image_timing "$d" "$d/image_timing.json"
python -m airwatch.image_timing_results "$d" "$d/image_timing.csv" "$d/image_timing_pairs.csv" --model "$d/image_timing.json"
python -m airwatch.image_timing_stream --check "$d"
python -m airwatch.image_timing_stream --check "$d" --source burst --budget wide --count 2
python -m airwatch.image_timing_stream --check "$d" --source noisy_reset --method linear --count 2
python -m unittest airwatch.test_image_timing
```

On 27 December 2026 UTC, test seeds 893000–893159 ran 07:32:59–07:34:05, fitting and calibration 07:34:38–07:34:45, evaluation 07:34:45–07:35:02 and sequential checks 07:35:38–07:36:01. The three checks replayed 2,160 histories of up to 16 simulated seconds. Decisions and release times matched. Score and distance differences were below 0.000001. Report processing p95 was 0.43–0.50 ms locally without rendering, detection, image ingestion or I/O.
