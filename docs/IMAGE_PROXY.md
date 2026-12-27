# What if the meaning of the timestamp changes?

**Replacing just 879 of 89,927 available position timestamps with later pulse times led to 275 false calls in 14,400 unshifted histories.** At roughly 5% substitution the count rose to 1,132. Discarding all correctly identified substitutions reduced that to zero on the same inputs. A source flag with 90% sensitivity and 1% rejection of good timestamps still left 127 false calls. These are synthetic substitutions, not measured provider error rates.

[Results](metrics/pulse/image_proxy.csv) · [Paired changes](metrics/pulse/image_proxy_pairs.csv) · [Frozen detector](IMAGE_DEFENSE.md)

When no source flag is available, the [mixed timing study](IMAGE_TIMING.md) tests whether the report history can identify misleading timestamps.

The [source reliability study](IMAGE_QUALITY.md) compares different flag sensitivities and shows what happens when a clock jumps despite correct source labels.

## Try the source check

```powershell
python -m airwatch.image_proxy_stream --demo -100 --source position
python -m airwatch.image_proxy_stream --demo -100 --source pulse
```

Both commands use the same numeric values. Only the first supplies the required source and returns a supported direction in the demo. The new offline reader accepts the [local event format](IMAGE_SPARSE.md) with a `time_source` field on each position report. Only `position` permits matching. Omitted or `unknown` values, `api`, `receipt` and `pulse` are treated as missing measurement times. Other labels are rejected. The last timestamped match remains frozen. The label must come from an independently understood data contract. The reader cannot verify that a source is telling the truth.

## Paired results

Across ten held-out synthetic views, 160 timing seeds and nine profiles, half of the original measurement timestamps are randomly missing. Each available timestamp has 50 ms jitter and 10 ms rounding. In the following table 4,560 are switched to the pulse time before applying that same noise. The external strict learned screen and all its coefficients are frozen.

| Treatment of available times | Suspect times left | False controls | Supported forward / backward | Within 5 m forward / backward |
|---|---:|---:|---:|---:|
| Trust all | 4,560 | 1,132 | 2,441 / 2,501 | 1,305 / 1,389 |
| Require at least 100 ms age at API time | 432 | 152 | 2,275 / 2,425 | 1,335 / 1,439 |
| Require at least 200 ms age at API time | 247 | 103 | 1,997 / 2,115 | 1,147 / 1,223 |
| Reject using imperfect flags | 450 | 127 | 2,379 / 2,524 | 1,379 / 1,485 |
| Reject using perfect flags | 0 | 0 | 2,387 / 2,558 | 1,409 / 1,519 |

Each count has 14,400 histories per arm. Support requires correct association, actual and estimated shifts beyond 10 m in the right direction and a quiet matched control. Perfect source flags changed false controls by −7.86 ± 0.23 percentage points relative to trusting all tags. Net support changed by −0.38 ± 0.09 / +0.40 ± 0.10 points. The positive change includes previously disqualified calls whose paired control became quiet. One standard error is estimated over ten blocks of 16 seeds and does not quantify variation across new scenes.

A 100 ms minimum age also rejects legitimate fresh data. There is no assumption that this is a valid provider rule. When a three-second burst switched all available tags to pulse time, trusting them led to 2,725 false controls, versus 307 with the minimum-age rule and 343 with imperfect source flags.

## Partial latency errors

As a separate stress test, move each position timestamp partway toward the later pulse. At 10% of that interval the learned screen still produced zero false controls, but supported estimates within 5 m fell from 3,111 to 2,414 of 28,800 shifted histories. At 20%, 30%, 50% and 100% the false controls reached 13, 640, 2,382 and 5,221. Perfect flags in this test discard all affected timestamps and therefore produce no calls. Silence does not imply reliable coverage.

## Reproduction

Use the same local synthetic camera cache and fresh output paths. Only aggregate results are distributed.

```powershell
$r = "Results/Recognition/weather"
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.image_geometry_trials "$r/Cadence836" "$d" --panel proxy892000x160 --until $until
python -m airwatch.image_proxy_results "$d" "$d/image_proxy.csv" "$d/image_proxy_pairs.csv"
python -m airwatch.image_proxy_stream --check "$d"
python -m airwatch.image_proxy_stream --check "$d" --channel burst --policy incomplete --count 2
python -m airwatch.image_proxy_stream --check "$d" --channel age10 --count 2
python -m unittest airwatch.test_image_proxy
```

On 27 December 2026 UTC, generation ran 07:27:04–07:28:12, evaluation 07:28:16–07:28:53 and sequential checks 07:29:32–07:29:53. The checks replayed 2,160 histories of up to 16 simulated seconds. All first call decisions and release times agreed. Score and distance differences were below 0.000001. Report processing p95 was 0.39–0.43 ms locally excluding rendering, image ingestion, detector inference and I/O.
