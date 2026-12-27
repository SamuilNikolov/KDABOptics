# How much can a timestamp source flag help?

Next study · [Independent clock jumps combined with source errors](IMAGE_JUMP.md)

**Filtering and recalibration together improved backward estimates within 5 m from 286 to 401 in 10,800 histories.** Most of the gain came from moving the threshold. Applying that same threshold without the flag already gave 390. A second problem remains. A 600 ms clock jump triggered 172 false calls in 10,800 controls even with a good source flag.

[Plan fixed before testing](IMAGE_QUALITY_PLAN.md) · [Counts](metrics/pulse/image_quality.csv) · [Changes against blind calibration](metrics/pulse/image_quality_pairs.csv) · [Control unions](metrics/pulse/image_quality_controls.csv) · [Model](metrics/pulse/image_quality.json)

## What the feed needs to tell us

A timestamp can describe the original position measurement, a later transmission or receipt. The simulator replaces 5% of available position times with a later pulse time. A separate simulated source label identifies 99% of these replacements on average, while also rejecting 1% of good tags. In this draw, 3,409 of 67,660 available tags were replaced. The filter missed 28 substitutions and discarded 620 good tags.

The reader receives only a timestamp and a source label for each report, alongside position, velocity, API and delivery times and delivered camera observations. It skips untrusted tags and retains the last accepted observation. No future evidence can change the first decision. This is a hypothetical quality contract. The measurements do not establish that a particular provider can meet it.

## Primary comparison

The logistic classifier evaluates each eligible pair before the first alert. It uses geometry, signed timing differences, motion and relative ages to predict a correctly associated displacement in the right direction within 5 m. The older [follow-up study](IMAGE_JOINT.md) applied a second decision after selecting a candidate. The experiments use different calibration challenges and timing seeds.

| Source handling | False controls on 5% substitutions | Forward / backward support | Forward / backward within 5 m | False histories across four challenges |
|---|---:|---:|---:|---:|
| No flags | 1 | 264 / 413 | 189 / 286 | 10 |
| Reject 1% of good tags only | 1 | 257 / 405 | 182 / 280 | 10 |
| Catch 90% of substitutions | 3 | 473 / 593 | 332 / 399 | 5 |
| Catch 99% | 3 | 472 / 597 | 332 / 401 | 3 |
| Catch 99.9% | 3 | 472 / 597 | 332 / 401 | 3 |
| Perfect source labels | 3 | 485 / 604 | 342 / 408 | 3 |

Every row has 10,800 histories per direction and 10,800 paired controls. The last column counts each control history once if it triggered in any of four scenarios, including a three-second substitution, a permanent change, clean timing and 5% substitutions. Each logistic threshold let through eight of 8,064 calibration histories across those same scenarios. The score weights remained fixed.

The planned 99% filter comparison gained **1.065 ± 0.116 percentage points backward** (123 gained, eight lost) and **1.324 ± 0.114 forward**. The control union fell by 0.065 ± 0.024 points, despite two more false calls in the 5% condition. All changes use one paired standard error across ten groups of 12 timing seeds. The same ten synthetic views repeat. Field uncertainty and calibration-set variation are outside these estimates.

A threshold check helps interpret the result. Using the 99% cutoff on completely unfiltered tags gave 332 / 390 precise forward / backward results, with four false calls on 5% substitutions. At this cutoff the filter added just 11 net backward successes and no forward successes. The gain of 115 counts both the different data and a different threshold.

## Failure cases and alternative rules

Under a 600 ms time-base jump, the 99% filter with the logistic score yielded just 69 / 23 precise results with **172 false calls**. With simultaneous substitutions there were 62 / 20 precise results and 164 false calls. A correct source label cannot guarantee a synchronized clock.

| Rule with 99% calibration | Precise forward / backward at 5% substitution | False union at 99% sensitivity | False union if sensitivity falls to 90% |
|---|---:|---:|---:|
| Camera and motion agreement | 655 / 597 | 25 | 292 |
| Earlier geometry classifier | 6 / 10 | 12 | 131 |
| New timing classifier | 332 / 401 | 3 | 5 |

The geometry classifier changed sharply when recalibrated for 99.9% sensitivity, reaching 1,672 / 1,734 precise results with six false control histories across four challenges. These tail thresholds depend on very few examples. The sensitivity comparison is exploratory. A threshold that assumes better flag reliability than the feed delivers can fail badly.

### Size and viewpoint

| Injected distance | Trials per direction | Within 5 m, no flags | Within 5 m, 99% filter |
|---|---:|---:|---:|
| 10–25 m | 2,700 | 2 / 14 | 11 / 24 |
| 25–45 m | 2,700 | 16 / 45 | 49 / 74 |
| 45–65 m | 2,700 | 34 / 80 | 81 / 111 |
| 65–120 m | 2,700 | 137 / 147 | 191 / 192 |

These are forward / backward counts for the new timing classifier. Of 332 precise forward results, 330 came from 6,480 DA62 histories and only two from 4,320 A320neo histories. The aircraft appear in different views and fly at different speeds. The result gives no basis to deploy this model for general traffic. A precise result requires correct visual association on both reports, actual and estimated displacement over 10 m in the expected direction, an absolute error at most 5 m and a silent paired control. Misses remain in the denominator.

## Local replay

```powershell
python -m airwatch.image_quality_stream --demo -70 --method agreement
python -m airwatch.image_quality_stream --demo -70 --method agreement --source receipt
python -m airwatch.image_quality_stream --demo -70
```

The first command gives a −70 m candidate at 6.6 s in an idealized crossing. Changing only the source to receipt withholds the call. The new logistic model also misses this example despite a valid label. A null result means the rule found no candidate. It cannot establish the absence of a displacement.

Use the [local event format](IMAGE_SPARSE.md) with `time_source` as in [the source study](IMAGE_PROXY.md). By default only `position` is accepted. An omitted source is unknown. The explicit `--level blind` comparison ignores labels. Other levels choose calibration thresholds. They never infer source reliability from the stream. No tower or live traffic settings changed.

### Reproduction with the local study inputs

```powershell
$r = "Results/Recognition/weather"
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.image_geometry_trials "$r/Cadence836" "$d" --panel quality896000x120 --until $until
python -m airwatch.image_quality "$d" "$d/image_quality.json"
python -m airwatch.image_quality_results "$d" "$d/image_quality.csv" "$d/image_quality_pairs.csv" "$d/image_quality_controls.csv" --model "$d/image_quality.json"
python -m airwatch.image_quality_stream --check "$d" --count 4
python -m airwatch.image_quality_stream --check "$d" --level s90 --cal s99 --method agreement --channel both --count 2
python -m airwatch.image_quality_stream --check "$d" --level perfect --method geometry --channel switch --count 2
python -m unittest airwatch.test_image_quality
```

The fitted classifier used 38,737 candidate pairs including 29,995 negatives on separate training views. Half of timestamps are available on average, with 50 ms jitter and 10 ms rounding. Each synthetic history lasts up to 16 s. On 27 December 2026 UTC, seeds 896000–896119 ran 08:04:33–08:05:39, fitting and calibration overlapped 08:05:32–08:05:39, scoring ran 08:05:57–08:06:17 and sequential checks 08:06:30–08:06:57. Decisions and times agreed over 2,160 histories and 26,754 reports. Distance differences stayed below 0.000001 m. Local p95 processing took 0.58–1.07 ms per report, excluding imaging, detection and I/O.
