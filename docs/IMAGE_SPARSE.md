# What if only half the 1 Hz reports have measurement times?

**Keep the last timestamped report and its original camera match.** Compare it to the next timestamped report, subject to the usual gap, viewing angle and continuity checks. On a synthetic panel with half the timestamps missing, this increased supported calls from 3,287 to 8,095 in 28,800 shifted histories. There was one false call in 14,400 controls, up from zero. Substituting API timestamps for missing measurement times gave 11,005 false calls.

The result is conditional on some position measurement timestamps being reliable. If none are available the new reader stays quiet. An API publication time or receipt time cannot establish when a position was measured. [Timing and pixels](IMAGE_BEARING.md) · [Without measurement timestamps](IMAGE_LOCAL.md)

The [distance estimation study](IMAGE_WEIGHT.md) compares seven ways to quantify the shift while holding these decisions fixed.

## Try the offline reader

```powershell
python -m airwatch.image_sparse_stream --demo -70
python -m airwatch.image_sparse_stream --demo 0
python -m airwatch.image_sparse_stream --demo 70 --method strict
```

In this exact synthetic approach, a 2.8 s change in hidden delay coincides with a position step at 6 s. The 5 and 6 s reports have no sample times. The reader compares reports 4 and 7, returning −70 m, no call and +70 m respectively. It decides at 7.6 s using the 4.2 s image. A negative estimate means the reported position is behind the observed aircraft along the direction of travel.

Omit the demo to read ordered local JSON lines using the [camera and report format](IMAGE_EPOCH.md). Supply `"sample": null` when a measurement time is unknown. Use one reader per reported track and fixed camera, with local times within a 20 s clip. The new reader preserves the original receipt order, rejects future timestamps for matching and never fills a missing time. No data are transmitted. The tower defaults are unchanged.

## What changed in the benchmark

The [two-report estimators](IMAGE_GEOMETRY.md) and their thresholds remain frozen. The default reader uses the protected logistic classifier. Both methods must link to a consistent visual track on both retained reports. The previous match is fixed at its own release. Later images cannot revise that match. The API gap must be 0.25–4.5 s and the absolute measurement gap at most 6 s. An available timestamp with no matching exposure still breaks the pair. No extrapolation is made through missing timestamps.

The four policies below use identical histories and the same random half of the measurement timestamps (90,299 of 180,347). Each row has 14,400 unshifted controls, 14,400 forward shifts and 14,400 backward shifts. Pairs are forward / backward. The first call must identify the right track on both reports, with actual and estimated shifts beyond 10 m in the correct direction and a quiet paired control. The within-5-m columns add a distance error limit and include abstentions in the denominator.

| Policy | False controls | Supported | Within 5 m | Mean delay (s) |
|---|---:|---:|---:|---:|
| Adjacent reports only | 0 | 1,581 / 1,706 | 923 / 1,007 | 0.52 / 0.48 |
| Last timestamped report | 1 | 3,927 / 4,168 | 2,224 / 2,374 | 0.93 / 0.84 |
| Hold last observed age up to 3 s | 2,792 | 3,776 / 4,029 | 1,720 / 1,869 | 0.73 / 0.54 |
| Fill with API time | 11,005 | 1,910 / 1,910 | 553 / 580 | 1.10 / 0.79 |

Paired gains over adjacent reports were **16.29 ± 0.46 and 17.10 ± 0.43 percentage points** for supported calls and **9.03 ± 0.33 and 9.49 ± 0.34** for measurements within 5 m. The false control change was +0.0069 ± 0.0069 points. These are standard errors over ten blocks of 16 timing seeds, conditional on the same ten synthetic clips. Delay is measured from the first released position displaced beyond 10 m to a supported call. Its denominator changes with the policy.

## Limits

Using the last timestamped report with the stricter motion rule and nominal calibration yielded 4,806 / 4,981 supported calls, but 22 false controls. With the protected classifier the smallest shifts remain difficult. Just 26 / 23 of 3,600 histories per direction in the 10–25 m band were supported. Under gradual changes only 60 / 57 of 1,600 per direction were measured within 5 m. A two-report position change can underestimate accumulated displacement.

| Available measurement times | False controls | Supported | Within 5 m |
|---|---:|---:|---:|
| All | 0 | 5,874 / 6,342 | 3,657 / 3,986 |
| 25% random loss plus 2 s outage near transition | 0 | 4,076 / 4,258 | 2,179 / 2,283 |
| One random 4 s outage | 0 | 2,868 / 3,087 | 1,605 / 1,772 |
| About one in four | 0 | 1,626 / 1,703 | 861 / 889 |
| Half, 100 ms jitter | 5 | 4,088 / 4,317 | 1,714 / 1,860 |
| Half, ±300 ms clock step at transition | 12 | 3,994 / 4,365 | 726 / 843 |
| None | 0 | 0 / 0 | 0 / 0 |

This second table uses the protected classifier with the last timestamped report. Default jitter is 50 ms, clipped at three standard deviations with 10 ms rounding. These stress conditions remove timestamp fields in addition to the original report losses, hidden delays and velocity bias. They do not simulate a specific provider. Five jittered timestamps in the step condition fell after their releases and were treated as unavailable. The ±300 ms clock step can preserve a plausible direction while spoiling the distance. A call indicates disagreement and cannot diagnose spoofing.

[Results by scenario](metrics/pulse/image_sparse.csv) · [Paired differences from adjacent reports](metrics/pulse/image_sparse_pairs.csv)

## Reproduction

The new evaluation seeds 887000–887159 reuse the same ten synthetic test clips across nine scenarios. Only aggregates are published. For a full replay use the local camera archive and fresh output paths.

```powershell
$r = "Results/Recognition/weather"
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.image_geometry_trials "$r/Cadence836" "$d" --panel sparse887000x160 --until $until
python -m airwatch.image_sparse_results "$d" "$d/image_sparse.csv" "$d/image_sparse_pairs.csv"
python -m airwatch.image_sparse_stream --check "$d"
python -m airwatch.image_sparse_stream --check "$d" --source loss --method strict
python -m airwatch.image_sparse_stream --check "$d" --source jump --count 2
python -m unittest airwatch.test_image_sparse
```

On 27 December 2026 UTC, generation ran 06:58:46–06:59:58, evaluation 07:00:03–07:00:29 and sequential checks with demos 07:02:26–07:02:53. Each history spans up to 16 simulated seconds. The three checks replayed 1,080, 1,080 and 540 histories respectively. Decisions, release times and estimates agreed with batch evaluation. Report processing p95 was 0.31–0.32 ms locally, excluding image ingestion, rendering, detector inference and I/O.
