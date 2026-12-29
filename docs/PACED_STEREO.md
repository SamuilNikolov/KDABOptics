# Measuring wall time with two moving-camera streams

**Allowing two stereo pairs in flight missed more deadlines in the measured replay.** The [cost-only estimate](STEREO_STAGES.md) predicted about 30 ms at the 95th percentile for either capacity. Measured completion age was 41 ms with one pair and 65 ms with two. A single midday crossing accounts for 325 of the 335 extra misses at 50 ms. Repeat timing is needed before selecting a production queue.

[Frame costs](metrics/paced_stereo_frames.csv) · [Matched states and radio outcomes](metrics/paced_stereo_outcomes.csv)

[Runner](../airwatch/paced_stereo.py) · [Audit](../airwatch/paced_stereo_audit.py) · [Matched report](../airwatch/paced_stereo_report.py)

## What finished by the deadline?

| Pairs in flight | Available stereo pairs | Median age | 95th percentile | Worst | Over 33.33 ms | Over 50 ms | Over 100 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| One | 7,169 | 24.45 ms | 40.93 ms | 177.58 ms | 622 | 241 | 56 |
| Two | 7,169 | 24.67 ms | 64.99 ms | 148.92 ms | 834 | 576 | 94 |

All 30 timed runs finished. The two schedules reproduced all reference detections and the same 1,601 supported states per schedule before deadlines. The 31 missing stereo exposures remained absent in both. More capacity let 292 frames meet the one-frame deadline that previously missed, but another 504 went in the other direction. One midday 737 recording missed 50 ms on 138 of 480 frames with one pair and 463 with two. Across the other 6,689 frames, misses were 103 and 113 respectively. This is one run per configuration on a shared laptop, with variable memory availability and background activity. It cannot isolate the effect of thread contention or weather.

| Delivery | Supported positions | Projected | Large position errors | Eligible 1 Hz histories | −25 m / +25 m | Displacement MAE |
|---|---:|---:|---:|---:|---:|---:|
| No deadlines | 1,601 | 0 | 24 | 2,908 | 1,562 / 2,761 | 3.89 m |
| One, wait 50 ms | 1,558 | 0 | 24 | 2,703 | 1,555 / 2,551 | 3.51 m |
| Two, wait 50 ms | 1,471 | 0 | 18 | 2,673 | 1,537 / 2,528 | 3.26 m |
| One, 50 ms with failure check | 1,609 | 51 | 24 | 2,937 | 1,564 / 2,791 | 3.90 m |
| Two, 50 ms with failure check | 1,608 | 137 | 24 | 2,934 | 1,564 / 2,787 | 3.90 m |

The failure check permits at most 200 ms of velocity projection and withholds after a completed failed estimate. It can recover some originally missing queries as well as late ones. Waiting 50 ms without projection retained 2,614 identical histories in the two queues, with 89 unique to one pair and 59 unique to two. Losing difficult cases can lower the reported error. A large position error is at least 20 m along the runway. The 3,840 scheduled histories repeat five passages over three skies. All five rows yielded zero directional calls at zero shift. All still showed the directional imbalance investigated in the [optical correction study](ROTATING_ANCHOR.md).

## Freeze the comparison

Use the same 15 recordings as the [rotation test](PROJECTIVE_REPLAY.md), 480 scheduled slots per recording. Repeat each with either one or two stereo pairs allowed in flight. Alternate which condition runs first between recordings. Each eye has a dedicated, ordered executor. A third executor groups the two results for a given slot and emits the predictions in order. No extra artificial service cost is added.

The input thread decodes cached 1,280 by 720 images and applies the simulated pinhole rotation and zoom to the second image. It can prepare one future pair but neither eye can process a slot before its nominal exposure at 30 Hz. No shared exposure is skipped to hide delays. Time starts when the initial pair is ready. Later input delays and waiting for room in the pipeline count against the deadline. Initial loading, rendering, network transport and report generation are excluded. The model has no injected camera transform at inference. It uses a reference image, calibrated principal point and image texture.

The first image initializes feature matching and includes worker startup. Timestamps use the monotonic wall clock. Observe eye start and finish times, group start and completion, input readiness, admission and second-eye fit duration. Validate monotonic order per worker, the limit on admitted pairs and the absence of early processing. Report the time between nominal exposure and finished stereo output, including missed deadlines. The primary comparison is the paired change in completion age on the same recording and slot. Service-time estimates from the earlier simulation use the same image keys.

## Separate wall time from decision quality

Rerun the original grouping logic after playback. Verify the per-frame predictions and votes and count differences against the prior detector traces. Use the original optical lock. Check 131 state queries per recording and reapply the [deadline rules](STEREO_STAGES.md#use-a-completed-failure-to-stop-extrapolation) to actual completion times. The state delivery and 1 Hz comparison are scored after recording, outside the timed part. No feeds or truth labels enter either detector.

Use the same simulated 1 Hz timing draws on both runs. The cost model's optical guard gave identical positions to the original lock in the rotation study. Compare matched missing and supported histories, ±25 m and ±40 m responses, false directions, height, along-axis speed and position errors. Track whether poor timing changed the output beyond any change in detection. An observed deadline miss can result from the producer, queue, inference or grouping. No inference about field accuracy or an independent sample size of thousands is intended.

## Does the midday slowdown repeat?

Yes for the crossing, with large variation between runs. We repeated every midday recording in both orders. The second block reversed the capacity order within each recording and rotated the starting recording by two places. All 9,600 additional stereo inputs reproduced both eyes' detections. Numbers below give one pair in flight followed by two.

| Block | All five, p95 age in ms | Over 50 ms / 2,400 | Crossing over 50 ms / 480 | Other four over 50 ms / 1,920 | Crossing histories ready / 256 |
|---|---:|---:|---:|---:|---:|
| Initial | 83.72 / 87.00 | 232 / 521 | 138 / 463 | 94 / 58 | 44 / 0 |
| First repeat | 41.00 / 283.80 | 36 / 415 | 18 / 394 | 18 / 21 | 190 / 0 |
| Second repeat | 48.05 / 61.76 | 111 / 212 | 96 / 212 | 15 / 0 | 72 / 0 |

The last column uses a 50 ms deadline from exposure with no projection. With two pairs in flight the crossing never supplied enough timely comparisons for any of the 256 repeated histories in any block. Projecting from a recent state until a known failure recovered 194, zero and 190 histories respectively. The other four recordings showed no consistent advantage. These are repeats on the same laptop and input slots. System load, order and passage content can all affect the measurements. There is no basis here for a general throughput guarantee.

[Matched timing and policy changes](metrics/midday_repeat.csv) · [Order and runner](../airwatch/repeat_midday.py) · [Audit](../airwatch/midday_audit.py)

## Local reproduction

The [admission experiment](ADMISSION.md) repeats the detectors on a reduced set of image pairs while retaining the complete 10 Hz query schedule.

The [receiver-side study](RECEIPT_CLOCK.md) applies the measured completion times to deadlines triggered by incoming 1 Hz reports.

Use the outputs of the rotation and stage studies and their original input directories. Set numerical libraries to a single thread. The runner requires an offset on the deadline and checks for stop files. It waits for available memory before starting a recording. A recording interrupted for memory is retried from its first frame and the interrupted start time is retained on eventual success. A completed job is reused only under the same manifest and trace digest. Avoid running other benchmarks concurrently.

```powershell
python -B -m airwatch.paced_stereo Results/rotation.sqlite Results/rotation Results/Original/pair Results/NewWeather/pair Results/paced --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m airwatch.paced_stereo_audit Results/rotation.sqlite Results/rotation Results/paced Results/paced.sqlite
python -B -m airwatch.paced_stereo_report Results/rotation.sqlite Results/stages.sqlite Results/paced.sqlite Results/paced-summary
python -B -m unittest airwatch.test_paced_stereo
python -B -m airwatch.repeat_midday Results/paced.sqlite Results/rotation Results/Original/pair Results/NewWeather/pair Results/noon --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m airwatch.midday_audit Results/rotation.sqlite Results/paced.sqlite Results/rotation Results/noon Results/noon.sqlite Results/midday_repeat.csv
python -B -m unittest airwatch.test_midday_audit
```

Keep archived camera inputs, job stamps, frame logs, manifests, SQLite databases and provenance sidecars local. Match observations by recording digest, capacity and slot or query tick. Match radio evidence by recording digest, capacity, policy and draw. The service table uses milliseconds. The local clock columns use seconds. Distances are metres and speeds metres per second. Output columns with `vs_one` compare to capacity one on the same slot, tick or draw. Lost and gained counts without that prefix compare against each run's own offline output.
