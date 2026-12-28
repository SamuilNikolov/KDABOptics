# Two live views on one simulated rooftop

**The offscreen tower rendered and analyzed 480 of 480 simultaneous camera pairs in the rain test.** It tracked both a departing Diamond and a taxiing Cessna. The same approach retained both tracks under backlighting but withheld every type label. A separate sunset pass dropped roughly one pair in five at 720p. The system cannot yet promise 30 Hz for every view.

[Capture metrics](metrics/live_audit.csv) · [Group audit](metrics/live_group_audit.csv) · [1 Hz replay](metrics/live_delivery.csv) · [Previous sequential test](PIXEL_PAIR.md#two-concurrent-image-streams)

## What ran live

One local Unreal process rendered two rectilinear views into the same frame. Both exposures have one simulator time, serial and capture clock. Each image went through the sensor response and its own Guarded 811 tracker. Two worker threads ran concurrently, followed by association, type voting and a causal position and velocity fit. We measured up to completion of these calculations. No GUI, remote service, video encoder, file replay or network delivery was in this path. The viewer defaults are unchanged.

The [capture](../airwatch/live_capture.py) uses local terrain and aircraft. It excludes streamed city imagery. The cameras occupy opposite corners of a hypothetical 20 m square centered on the modeled MicaPlex mount. This gives 28.28 m separation normal to the middle sightline. Each points 0.65° inward. The simulation checks realized positions and orientations and rejects truth-bearing input. This is an unsurveyed placement within the current rig's ±10 m per-axis controls. It does not test a 250 m baseline, physical roof access or hardware clock synchronization.

Each take covers 16 simulated seconds, with 480 possible simultaneous pairs. The producer steps by 1/30 s per render and is capped at 30 Hz. The subscriber copies the newest available pair, with no backfill or repeated images. An absent slot has no estimate. Counts include startup after the playback command. Detector initialization on the first frame cost 164 ms of processing on the first daylight take. Later takes prepared both calibrated analyzers before release without presenting any images to them. Setup time in the table files covers this extra preparation, excluding engine startup, loading the initial networks and lens settling.

| 1280 × 720 per eye | Group online | Processed / 480 | Output pairs/s | p95 processing | p95 total | Over 100 ms |
|---|---|---:|---:|---:|---:|---:|
| DA42 daylight 1 | No | 476 | 30.03 | 20.29 ms | 63.55 ms | 1 |
| DA42 daylight 2 | No | 479 | 29.92 | 23.10 ms | 67.72 ms | 2 |
| DA42 rain 1 | No | 480 | 29.97 | 24.68 ms | 71.27 ms | 0 |
| DA42 rain 2 | Yes | 480 | 29.98 | 26.54 ms | 72.40 ms | 1 |
| DA42 backlit 1 | No | 476 | 29.70 | 29.70 ms | 82.43 ms | 5 |
| DA42 backlit 2 | Yes | 478 | 29.83 | 32.52 ms | 92.16 ms | 5 |
| C172P sunset 1 | No | 385 | 23.96 | 44.44 ms | 114.16 ms | 146 |
| C172P sunset 2 | Yes | 385 | 23.99 | 45.87 ms | 114.15 ms | 153 |

Processing starts after subscriber receipt. Total latency begins at the engine tick timestamp, including the asynchronous GPU readback and the CPU copy. **Every result took longer than one 33.33 ms frame period** even when throughput reached 30 pairs/s. Rates use completed intervals from first to last output, so startup can make the short-run estimate slightly higher than 30. The recorded durations, frame counts and serial gaps are separate. No GPU skips were recorded. Background alignment work continued. These are single observations, not repeatable hardware limits. The second sunset take used a 768-pixel cube instead of 1024. It is not a controlled comparison of the two trackers.

## Where two aircraft confused the selector

The [buffered selector](ACQUISITION.md) requires one dominant pair. Two well-supported pairs caused it to abstain throughout both rain and backlight runs. In the first sunset run it selected a different airplane than the intended Cessna. All 22 motion outputs in that take failed the intended-subject audit. Its large position residuals are association failures.

The exploratory [group selector](../airwatch/live_group.py) compares each pair only with alternatives claiming the same track in either eye. A pair needs 30 geometrically compatible exposures and 1.5 times its strongest competing support in a trailing two-second window. It locks IDs exclusively, voting every half second between seconds 2 and 6. It never reuses an assigned ID. A reported type requires at least one label and no disagreement. No majority vote across time or carry-forward fills a missing result.

We developed this after observing the rain failure. Three of the initial eight takes ran both policies inline. For the others the group policy used recorded detections afterward. We verified the live outputs by replay. Only then did the [audit](../airwatch/live_group_audit.py) assign a reference name if at least 80% of opening correspondences were closest to that actor and within the projected anchor tolerance in both images. We count subsequent agreements, other matches and unassigned observations independently. This is a projection-based audit and does not identify a particular flight from pixels alone.

- Rain take 2 produced 419 post-lock DA42 matches and 337 C172P matches. All 756 pair votes agreed with their simulated types and passed the proximity check. The two tracks yielded 110 and 114 motion solutions, respectively, out of 131 requested checkpoints per subject.
- Backlight take 2 kept 414 and 339 matched observations respectively, with **zero** type votes. It produced 50 and 116 motion solutions. Tracking a body or light does not guarantee enough detail for classification.
- Both sunset takes generated a third track with no supported aircraft identity. In take 2 it produced 94 unsupported motion estimates. The Cessna track had 331 paired slots, with 107 correct and 63 wrong labels. Visual review showed closely spaced bright fragments near the other airplane. A one-to-one rule on tracker IDs cannot guarantee one output per physical object.

## Timing the 1 Hz comparison

The [delivery study](../airwatch/live_delivery.py) is a **post-capture simulation**. It uses the measured start and completion times and the [same 1 Hz report model](ACQUISITION.md#1-hz-comparison-coverage). It has no real ADS-B input. For the exploratory fast selector, designate the only fast candidate after three consecutive 10 Hz fits of at least 15 m/s horizontal speed. Stop looking after six seconds and never relabel earlier samples. This targets one moving aircraft among slow neighbors. It cannot serve as general identity resolution. Neither backlit take met the gate.

At each observed query, latest uses the last completed estimate at the start of that tick. Project uses the same estimate and extrapolates by its measured optical velocity over the **simulation** time gap. Hold allows another 100 ms of wall time, with the same projection. Neither uses later exposures or bridges more than 250 ms of simulation time. Wait requires that exact exposure with no deadline or substitution. Missing query ticks are unavailable to every method.

| Fast selector, eight runs | 3D outputs / 1,048 | Scored / 2,048 | Fresh false alerts | Aged false alerts | Fresh shifts within 10 m | Aged shifts within 10 m |
|---|---:|---:|---:|---:|---:|---:|
| Latest | 612 | 843 | 6 | 246 | 1,384 | 530 |
| Project | 612 | 843 | 5 | 287 | 1,374 | 492 |
| Hold 100 ms | 644 | 962 | 7 | 333 | 1,578 | 572 |
| Wait | 637 | 923 | 6 | 318 | 1,510 | 550 |

The shift denominator is 4,096 scheduled ±40 m changes. Age adds 150–800 ms to the report in the late window. Each run has 256 repeated draws per sign. Repeated takes share paths and random draws. These outcomes cannot establish performance on independent flights. Hold recovered more comparisons by reusing 87 prior solutions. Projection alone failed to improve displacement accuracy over latest. Deliberately comparing a stale optical estimate can partially cancel an old report, so a lower false count alone is insufficient grounds to prefer it.

## Sunset resolution sweep

Three further runs used the C172P sunset scene with the same 1024-pixel cube, both policies active and one native sensor size per run. The last columns refer to the post-hoc fast selector with exact exposure matching. The type column counts [group votes](metrics/scale_live_group_audit.csv) on the Cessna track. The numerical fit can use a well-tracked body even when the visual type is wrong.

| Sensor per eye | Pairs received | Pairs/s | p95 total | Cessna correct / labeled | Along MAE | 1 Hz scored / 256 |
|---|---:|---:|---:|---:|---:|---:|
| 960 × 540 | 469 | 29.27 | 100.32 ms | 99 / 131 | 4.08 m | 159 |
| 1280 × 720 | 393 | 24.52 | 114.07 ms | 0 / 151 | 4.46 m | 156 |
| 1536 × 864 | 305 | 19.00 | 126.93 ms | 66 / 145 | 3.23 m | 32 |

[Timing data](metrics/scale_live_audit.csv) · [Delivery and error sums](metrics/scale_live_delivery.csv)

The highest resolution gave a smaller error on the subset of solved queries, but only 71 of 131 checkpoints survived versus 116 at the lowest resolution. Fresh ±40 m shifts recovered within 10 m fell from 244 to 52 out of 512 scheduled. A single run at each resolution cannot separate sensor scale, sampling differences, lost frames and background load. We kept the existing resolution defaults. The standard two-view transport is limited to a 1536-pixel edge. These runs make no dual-4K performance claim.

## Reproduction

Use the same local Windows Unreal build and dependencies as [the sequential runs](PIXEL_PAIR.md#reproduce). No interactive editor or remote tiles are needed. The first two checks use the public tables and unit tests. The capture examples run one at a time and require fresh output directories. If the guarded weights are unavailable the automatic profile falls back to a different model. The complete outputs and samples remain local.

```powershell
python -B airwatch/check_live_pair.py
python -B -m unittest airwatch.test_live_pair airwatch.test_live_group airwatch.test_tower
python -B -m airwatch.live_capture roll42 high-noon 1 --cold
python -B -m airwatch.live_capture roll42 high-noon 2
python -B -m airwatch.live_capture roll42 cold-front 1
python -B -m airwatch.live_capture roll42 cold-front 2 --group
python -B -m airwatch.live_capture roll42 backlight 1
python -B -m airwatch.live_capture roll42 backlight 2 --group
python -B -m airwatch.live_capture trainer sunset 1
python -B -m airwatch.live_capture trainer sunset 2 --group --cube 768
python -B -m airwatch.live_capture trainer sunset 3 --group --edge 960
python -B -m airwatch.live_capture trainer sunset 4 --group --edge 1280
python -B -m airwatch.live_capture trainer sunset 5 --group --edge 1536
$base = Get-ChildItem Results/PixelPair/live -Directory |
  Where-Object { $_.Name -match '^(roll42_(high-noon|cold-front|backlight)|trainer_sunset)_[12]$' } |
  Sort-Object Name | Select-Object -ExpandProperty FullName
$scale = Get-ChildItem Results/PixelPair/live -Directory |
  Where-Object { $_.Name -match '^trainer_sunset_[345]$' } |
  Sort-Object Name | Select-Object -ExpandProperty FullName
foreach ($module in 'live_audit','live_group_audit','live_delivery') {
  python -B -m "airwatch.$module" "Results/$module.csv" @base
  python -B -m "airwatch.$module" "Results/scale_$module.csv" @scale
}
```

The measurement path stores only optical outputs, processing timestamps, calibration and three diagnostic pairs per run. The local renderer log can contain machine-specific paths. Keep the entire output folder private. Capture aborts if a tracker resets, calibration changes or simulation times are unordered. The audit verifies the live motion against a replay using the same delivered frames before consulting the simulated trajectory. Unknown associations are not proof of a third aircraft.
