# Measuring wall time with two moving-camera streams

**Protocol in progress.** The [queue experiment](STEREO_STAGES.md) combined service times from separate runs and assumed the two processors could work independently. The next test runs both eye detectors, image-based second-eye registration and grouping at the same time. No results from partial recordings enter the aggregate.

[Runner](../airwatch/paced_stereo.py) · [Audit](../airwatch/paced_stereo_audit.py) · [Matched report](../airwatch/paced_stereo_report.py)

## Freeze the comparison

Use the same 15 recordings as the [rotation test](PROJECTIVE_REPLAY.md), 480 scheduled slots per recording. Repeat each with either one or two stereo pairs allowed in flight. Alternate which condition runs first between recordings. Each eye has a dedicated, ordered executor. A third executor groups the two results for a given slot and emits the predictions in order. No extra artificial service cost is added.

The input thread decodes cached 1,280 by 720 images and applies the simulated pinhole rotation and zoom to the second image. It can prepare one future pair but neither eye can process a slot before its nominal exposure at 30 Hz. No shared exposure is skipped to hide delays. Time starts when the initial pair is ready. Later input delays and waiting for room in the pipeline count against the deadline. Initial loading, rendering, network transport and report generation are excluded. The model has no injected camera transform at inference. It uses a reference image, calibrated principal point and image texture.

The first image initializes feature matching and includes worker startup. Timestamps use the monotonic wall clock. Observe eye start and finish times, group start and completion, input readiness, admission and second-eye fit duration. Validate monotonic order per worker, the limit on admitted pairs and the absence of early processing. Report the time between nominal exposure and finished stereo output, including missed deadlines. The primary comparison is the paired change in completion age on the same recording and slot. Service-time estimates from the earlier simulation use the same image keys.

## Separate wall time from decision quality

Rerun the original grouping logic after playback. Verify the per-frame predictions and votes and count differences against the prior detector traces. Use the original optical lock. Check 131 state queries per recording and reapply the [deadline rules](STEREO_STAGES.md#use-a-completed-failure-to-stop-extrapolation) to actual completion times. The state delivery and 1 Hz comparison are scored after recording, outside the timed part. No feeds or truth labels enter either detector.

Use the same simulated 1 Hz timing draws on both runs. The cost model's optical guard gave identical positions to the original lock in the rotation study. Compare matched missing and supported histories, ±25 m and ±40 m responses, false directions, height, along-axis speed and position errors. Track whether poor timing changed the output beyond any change in detection. An observed deadline miss can result from the producer, queue, inference or grouping. No inference about field accuracy or an independent sample size of thousands is intended.

## Local reproduction

Use the outputs of the rotation and stage studies and their original input directories. Set numerical libraries to a single thread. The runner requires an offset on the deadline and checks for stop files. It waits for available memory before starting a recording. A recording interrupted for memory is retried from its first frame and the interrupted start time is retained on eventual success. A completed job is reused only under the same manifest and trace digest. Avoid running other benchmarks concurrently.

```powershell
python -B -m airwatch.paced_stereo Results/rotation.sqlite Results/rotation Results/Original/pair Results/NewWeather/pair Results/paced --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m airwatch.paced_stereo_audit Results/rotation.sqlite Results/rotation Results/paced Results/paced.sqlite
python -B -m airwatch.paced_stereo_report Results/rotation.sqlite Results/stages.sqlite Results/paced.sqlite Results/paced-summary
python -B -m unittest airwatch.test_paced_stereo
```

Keep archived camera inputs, job stamps, frame logs, manifests, SQLite databases and provenance sidecars local. Match observations by recording digest, capacity and slot or query tick. Match radio evidence by recording digest, capacity, policy and draw. The service table uses milliseconds. The local clock columns use seconds. Distances are metres and speeds metres per second. Output columns with `vs_one` compare to capacity one on the same slot, tick or draw. Lost and gained counts without that prefix compare against each run's own offline output.
