# KDAB Optics

**[Read the IEEE/ION PLANS paper](paper/manuscript.pdf)** · [Research status and limitations](docs/RESEARCH_STATUS.md) · [Outline](paper/outline.pdf) · [Editable LaTeX](paper/PLANS-LaTeX.zip)

[Research tickets](docs/TICKETS.md) · [Real video checks](docs/FOOTAGE.md) · [1 Hz timing study](docs/COHERENCE.md)

A real-time, visual simulation of Daytona Beach International Airport from the MicaPlex research park. Watch a departure through a fixed runway lens, switch to six independent rooftop views, or drive aircraft and cameras from a local application.

![Simulated departure from MicaPlex with the runway in view](docs/Rooftop.png)

[Download the recordings](https://github.com/SamuilNikolov/KDABOptics/releases/tag/v1.0.0) · [Build and run](docs/SETUP.md) · [Camera controls](HYBRID.md) · [Weather](WEATHER.md) · [Live inputs](docs/RUNTIME.md) · [Benchmarks](docs/BENCHMARKS.md) · [Data sources](docs/SOURCES.md)

**[Open the virtual tower](docs/TOWER.md)** with `Tower.cmd` after workstation setup. Drag to look around, right-click to aim the recognition lens and press **D** for a close-up. The default sequence alternates departures and landings using local scenery.

## Optical recognition research

[Manuscript sources and build instructions](paper/README.md) · [Evidence for all four figures](docs/PAPER_EVIDENCE.md#manuscript-figures-and-supplementary-plots) · [Threshold and coverage tradeoffs](docs/PROJECTION_THRESHOLDS.md) · [Rooftop validation plan](docs/ROOFTOP_VALIDATION.md)

Run `python -I -S -B paper/verify.py` from the repository root with Python 3.11 or later to [check the public evidence](docs/PAPER_EVIDENCE.md#verify-the-public-evidence). The [primary results](docs/PAPER_EVIDENCE.md#how-to-read-table-i) distinguish all scheduled comparisons from those that retained a usable optical track and enough reports.

**[Compare a 1 Hz report directly with a calibrated image](docs/REPORT_PROJECTION.md)**. The single-camera experiment separates lateral and along-track errors, timing uncertainty and missed observations. It includes a [frozen protocol](docs/PROJECTION_PLAN.md) and paired aggregate data for two recognition profiles.

**[Test two camera placements against lateral movement](docs/PAIR_MOTION.md)**. A simulated second viewpoint improved position estimates when the aircraft moved off the runway centerline. Hidden report age remained a major source of false alerts.

**[Compare one recorded landing with archived ADS-B](docs/FLIGHT_RESEARCH.md)**. A 1.44 s clock adjustment could explain an apparent 99 m position gap. The accompanying simulations test how changing zoom biases speed and how fitting the clock can conceal an injected displacement.

**[Read the 1 Hz results and chart](docs/FORWARD_FINAL.md)**. Camera correction helped when reported speed was wrong. Shared delays still triggered responses in 22.48% of unshifted confirmation histories. Run `python airwatch/forward_check.py` to verify the public tables without Unreal.

**[Audit one camera track against 1 Hz reports](docs/IMAGE_SESSION.md)** with `python -m airwatch.image_session --demo -70`. The local replay shows where observations were lost and when four frozen rules disagree. Start with [the clock stress test](docs/IMAGE_BROAD.md), [threshold sensitivity](docs/IMAGE_STABILITY.md) and [the rooftop checklist](docs/PHONE_PILOT.md). These are synthetic experiments. A mismatch alone cannot identify spoofing or jamming.

For a 1 Hz feed with intermittent position measurement times, try `python -m airwatch.image_defense_stream --demo -100`. The [clock error comparison](docs/IMAGE_DEFENSE.md) shows when to withhold an alert and why the distance can still be wrong. See also [timing versus camera resolution](docs/IMAGE_BEARING.md), [missing timestamps](docs/IMAGE_SPARSE.md), [distance estimates](docs/IMAGE_WEIGHT.md) and [uncertainty intervals](docs/IMAGE_BAND.md). These offline studies use synthetic inputs.

For a [first discrepancy estimate without a position sampling timestamp](docs/BLIND_FIRST.md), run `python -m airwatch.blind_stream --demo -65` and compare with `--demo 65`. The synthetic tests show why the direction matters. The [timestamped replay](docs/TAG_STREAM.md) examines a different case where the original measurement time is available.

The [small-shift study](docs/FIRST_CALIBRATION.md) measures first-alert accuracy. The [matched latency experiment](docs/AGE_CANCEL.md) shows when a real displacement can be invisible to the detector and [tests velocity as additional evidence](docs/CANCEL_VELOCITY.md).

For a [1 Hz API and camera replay](docs/API_HIDDEN.md) without a second receiver or sample clock, run `python -m airwatch.api_stream --demo -110`. This diagnostic compares six estimates at the same first alert.

Try `python -m airwatch.transient_stream --demo 110` to [separate a forward shift from a brief delay](docs/TRANSIENT.md) and see a signed estimate with an empirical uncertainty interval.

For a [backward shift and its timing ambiguity](docs/BACKWARD.md), compare `python -m airwatch.backward_stream --demo -110 --budget standard` with the same command using `--budget expanded`.

To compare [nine displacement estimates on one alert](docs/BRIDGE_SIZE.md), run `python -m airwatch.bridge_size_stream --demo -110 --delay 1.8`. The study also tests shifts larger than the training examples.

Try `python -m airwatch.bridge_range_stream --demo -160 --delay 1.8` for the [broader training study](docs/BRIDGE_RANGE.md). It measures how a small proportion of very stale reports changes false alerts and displacement errors.

To see a stale report produce a false estimate and then get withheld, run `python -m airwatch.bridge_delay_stream --demo 0 --delay 4.8`. The [delay study](docs/BRIDGE_DELAY.md) compares 72 decision rules and measures how many real shifts they miss.

Run `python -m airwatch.bridge_review_stream --demo -160 --delay 2.8` to [review the same fix with later observations](docs/BRIDGE_REVIEW.md). The replay separates the original decision from reviews at 1.5, 3.5 and 6 seconds.

For [one decision across all four looks](docs/REVIEW_WATCH.md), run `python -m airwatch.review_watch_stream --demo -210 --delay 2.8`. This experiment checks whether the velocity field is fresher than the position field.

The [paired training study](docs/CLOCK_TRANSFER.md) changes the timing of velocity while holding reported positions fixed. Run `python -m airwatch.clock_transfer_stream --demo -160 --delay 2.8` and compare with `--method strong`.

The [camera timing experiment](docs/IMAGE_EPOCH.md) tests what happens when an API timestamp is mistaken for the time an aircraft measured its position. Try `python -m airwatch.image_epoch_stream --demo -55 --lag 2.8` and repeat with `--missing`.

For a [near-head-on approach](docs/IMAGE_GEOMETRY.md), compare `python -m airwatch.image_geometry_stream --demo -70 --method g15` with `--method strict`. The study also tests how clock errors affect a learned decision rule.

Try the [three-fix replay without measurement timestamps](docs/IMAGE_TRIPLE.md) with `python -m airwatch.image_triple_stream --demo 100 --lag 0.3`. Repeat with `--lag 1.8` to see a delay hide the same forward shift.

The [cache challenge](docs/IMAGE_CACHE.md) compares training on stale reports with changing only the decision thresholds. Run `python -m airwatch.image_cache_stream --demo 100 --depth 0` and repeat with `--depth 1`.

The [five-report comparison](docs/IMAGE_CONTEXT.md) tests longer optical histories and extra training on false alarms. Try `python -m airwatch.image_context_stream --demo 100 --method hard`.

The [same-view calibration study](docs/IMAGE_LOCAL.md) measures how the choice of unshifted examples changes both false alarms and missed shifts. Try `python -m airwatch.image_local_stream --demo 100`.

For an instrumented simulation, try `python -m airwatch.relative_stream --demo 44` and `python -m airwatch.relative_stream --demo 0 --fault both`. The [counter experiment](docs/COUNTER_CLOCK.md) shows how shared timing errors can create a false alert even with a camera.

For a [signed displacement check on each new position](docs/ANCHOR_STREAM.md), run `python -m airwatch.anchor_stream --demo diamond --along-m 60`. The model can leave the direction unresolved. [Camera pointing and timing tests](docs/OPTICAL_FAULTS.md) show how the same model can flag an unshifted aircraft. These are synthetic replays.

**[Review a 1 Hz camera and position trace](docs/TRACK_REVIEW.md)** in the [Airwatch environment](docs/RECOGNITION.md). Run `python -m airwatch.track_review --timing reported`, then `python -m airwatch.track_review`. The bundled Diamond example shows how an older position can hide a 25 m change and why the camera may still leave the direction uncertain.

Run `python -m airwatch.gateway_demo` for [a 1 Hz timing ambiguity demonstration](docs/GATEWAY_ASYNC.md). It shows when the camera and report stream can look identical under two different causes.

[Single-target timing diagnostics](docs/KINEMATIC_CLOCK.md) compare turns, acceleration, angular tracks and hidden latency without requiring other aircraft or a second receiver.

[Hidden latency at 1 Hz](docs/LATENCY_PLAN.md) compares camera agreement, timing guards and learned models on matched synthetic replays.

[Camera evidence](docs/IMAGE_SUPPORT.md) tests whether changing only the bearings changes the decision. [Shared clock experiments](docs/PEER_CLOCK.md) quantify when other aircraft can help estimate a gateway delay.

Run `python -m airwatch.epoch_demo` in the [Airwatch environment](docs/RECOGNITION.md) to compare a position shift in the simulator with an unreported cache delay on the same camera track. [See the measured gains, false alerts and rooftop recording checklist](docs/EPOCH_RESULTS.md).

Run `python -m airwatch.sparse_demo` in the Airwatch environment to see when a 25 m backward shift and a stale report look identical. [Review the 1 Hz displacement results](docs/SPARSE_RESULTS.md) for the timing requirements, camera evidence and streaming commands.

Start with [what one camera can check](docs/INTEGRITY_STATUS.md) for two short replays, measured displacement limits, timing errors and the field checklist.

For a once-per-second feed, run `python -m airwatch.freshness_demo` in the Airwatch environment. [Compare 1, 2, 5 and 10 Hz](docs/FRESHNESS_RESULTS.md) with delayed delivery, stale positions, repeated snapshots, packet loss and a two-second outage.

Run `python -m airwatch.replay_check` in the Airwatch environment to reproduce [two 16-second synthetic comparisons](docs/REPLAY_CHECK.md) using the included optical observations and report streams. One catches a lateral and vertical shift. The other shows why 150 m of extra reported distance can leave the bearing unchanged.

[Compare abrupt changes](docs/JOINT_CHANGE.md) · [Measure velocity over an interval](docs/CHORD_VELOCITY.md) · [Check timing under drift](docs/MOTION_CLOCK.md) · [Plan a second optical station](docs/PAIRED_BEARINGS.md)

[Measure a simulated ADS-B discrepancy](docs/DISPLACEMENT.md) · [Connect normalized position reports](docs/INTEGRITY.md) · [View results](docs/metrics/displacement_835/summary.csv)

[Bound displacement across the sightline](docs/TRANSVERSE_UNCERTAINTY.md) · [Estimate height when depth is uncertain](docs/HEIGHT_PROFILE.md)

[Height sensitivity to horizontal error](docs/ELEVATION.md) · [Growing discrepancies and timing changes](docs/TRANSVERSE_TREND.md) · [Changing noise levels](docs/RAPID_SCALE.md)

[Replay all single-camera comparisons in one stream](docs/TRACK_STREAM.md) · [Inspect the 16-second A320neo comparison](docs/EVIDENCE_PASS.md)

[Test height under report loss](docs/INTERMITTENT_HEIGHT.md) · [Cross-check height and depth from apparent wingspan](docs/SPAN_COMPONENTS.md)

[Compare report rates and packet loss](docs/REPORT_STEPS.md) · [Download the rate study table](docs/metrics/cadence_836/summary.csv)

[Check reported velocity against camera motion](docs/TRANSVERSE_VELOCITY.md) · [See how range errors can mask a speed change](docs/VELOCITY_SCALE.md)

[Compare optical calibration policies on short and long tracks](docs/OPTICAL_STARTUP.md)

[Compare body attitude, height and slant range across native Diamond views](docs/POSE_COMPARISON.md)

[Evaluate delayed and reordered measurements](docs/DELIVERY.md) · [Separate clock uncertainty from position errors](docs/CLOCK_AMBIGUITY.md)

[Explore the effect of flight geometry on discrepancy detection](docs/PHASE_SENSITIVITY.md) · [Check how often optical support survives screening](docs/metrics/support_840/summary.csv)

The single-aircraft experiment changes a WGS84 report while keeping the rendered motion and camera estimates fixed. The main output measures the displacement perpendicular to the camera's line of sight. A displacement directly along the bearing can remain invisible. Run `python -m airwatch.check_displacement` to verify the archived numerical results.

[Run the visual tracker](docs/RECOGNITION.md) · [Experiments and limits](docs/AIRWATCH_RESULTS.md) · [Machine-readable scores](docs/metrics/airwatch)

The Python tracker uses calibrated rooftop images to find motion and classify aircraft outlines. It compares visual bearings with timestamped reports only after inference. The models run locally. All recognition results here use simulated imagery.

**The next field milestone is a supervised camera pilot.** In two [held-out weather conditions](docs/WEATHER_RESEARCH.md#held-out-results), the guarded system correctly typed 95.18% of exposures of the aircraft the camera framed and 25.96% of other fully projected aircraft. The longest continuous DA62-to-DA42 error lasted 6.55 seconds. The results do not establish reliable aircraft identification or spoofing alerts.

| Research question | Where to start |
|---|---|
| What should we capture on a phone? | Use the [field checklist](docs/PHONE_PILOT.md) and [fixed-view comparison](docs/WEATHER_RESEARCH.md#fixed-micaplex-camera-layouts). Check the actual optical field of view, readout time and clock before relying on pose estimates. |
| What does more resolution buy? | See the [matched 720p and Full HD trials](docs/WEATHER_RESEARCH.md#native-resolution-and-release-settings), [frame sampling](docs/WEATHER_RESEARCH.md#sampling-a-30-hz-camera-under-a-fixed-compute-budget) and [4K delivery limits](docs/WEATHER_RESEARCH.md#compact-uhd-transfer). |
| How stable are aircraft types? | Compare [seven recipes across twelve seeds](docs/WEATHER_RESEARCH.md#final-comparison-across-twelve-training-seeds), [six finishes](docs/WEATHER_RESEARCH.md#agreement-under-paint-changes) and [errors by view angle](docs/WEATHER_RESEARCH.md#model-errors-by-aircraft-angle-and-size). |
| What did stabilization change? | Recreate the [15-second camera demonstration](docs/WEATHER_RESEARCH.md#camera-vibration-and-stabilization) and inspect the [rolling readout results](docs/WEATHER_RESEARCH.md#correcting-row-dependent-motion). |
| Can I replay recognition without Unreal? | The [portable replay](docs/WEATHER_RESEARCH.md#portable-guarded-replay-from-video) packages four local development clips and five models. Windows is measured. Apple Silicon still needs a hardware run. |

The current research artifacts are local to the experiment workspace. The earlier gallery release below contains the simulation recordings. Preserve the [source notices](docs/SOURCES.md) and keep provider credits visible.

The [paced 4K replay](docs/WEATHER_RESEARCH.md#paced-4k-after-training) processed 539 of 540 scheduled frames in each of four runs after training ended. The [live Unreal capture](docs/WEATHER_RESEARCH.md#compact-uhd-transfer) still fell short of 30 Hz.

To check the archived research results from the repository root, run `python -m airwatch.check_archive` with Python 3.11 or later. It checks 78 table hashes across 18 studies, reconciles the held-out error episodes and checks reused controls. This takes no model downloads, GPU or simulator. Replaying the original experiments requires the local inputs described in the [research log](docs/WEATHER_RESEARCH.md).

## Watch without installing Unreal

**Short downloads** · [Runway film, 12.7 MB](https://github.com/SamuilNikolov/KDABOptics/releases/download/v1.0.0/Rooftop.mp4) · [Lens grid, 2 MB](https://github.com/SamuilNikolov/KDABOptics/releases/download/v1.0.0/LensGrid.mp4) · [Scene comparison, 27.4 MB](https://github.com/SamuilNikolov/KDABOptics/releases/download/v1.0.0/RoofPair.mp4)

Download **KDAB-Review.zip** from the [private release](https://github.com/SamuilNikolov/KDABOptics/releases/tag/v1.0.0). Extract the entire archive into a short path such as `C:\KDABReview`. Open `Results\Overnight\Review\index.html` locally. No engine, API key or tile streaming is required for playback.

| Start with | What to look for |
| --- | --- |
| `Rooftop.mp4` | Five runway passes in 90 seconds. A 737-900ER, A320neo, DA42, C172P and DA62 appear in that order. |
| `RoofPair.mp4` | Earlier and revised simulations of the same flight paths. Look at the engine inlets, shadows, roofs and tree line. |
| `LensGrid.mp4` | One bearing across six separately recorded configurations. |
| `Array.html` | Synchronized feeds from six optical centers within each recording. |
| `Conditions.mp4` and `Precipitation.mp4` | Daylight, haze, low sun, overcast, rain, storms and synthetic snow. |
| `FieldReview.md` | Viewing guide, comparison limits and the field measurements needed next. |

The main archive contains the full MP4 gallery, original live MP4 takes, camera records, timing tables and HTML pages. The eight optional **Sensor-*.zip** files supply the lossless MKV downloads linked from `Lossless.html`. Extract those into the same root. **KDAB-Lidar.zip** is for rebuilding terrain and site geometry. It is unnecessary for playback or the supplied scene.

## Run the simulation

The tested environment uses Windows x64, Unreal Engine **5.6.1**, Cesium for Unreal **2.18.0**, Python **3.13** and DX12. Follow [the setup guide](docs/SETUP.md) for compiler requirements, the local build and private ion configuration. These commands run from the repository root after setup. Close each viewer with **Esc** before opening another.

```powershell
# Validate a lens setup without launching Unreal or streaming tiles
.\MicaPlex.ps1 -Realistic -Ring -Projection stereographic -Field 180 -Tilt 17 -Edge 768 -PreviewSettings

# Run the local terrain scene without ion
.\MicaPlex.ps1 -Offline -Aircraft C172P -Autoplay

# Stream the surrounding city through your own Cesium ion project
.\MicaPlex.ps1 -Realistic -Aircraft B739 -Autoplay
.\MicaPlex.ps1 -Realistic -Ring -Projection stereographic -Field 180 -Tilt 17 -Edge 768 -CubeSize 768
```

Use **1–6** to select a camera, **0** to see the array, **W** to cycle weather and **[** or **]** to move time in half-hour increments. Streaming draws on your account's quota. The visual launcher runs without an image recognition service.

## What the measurements support

| Recorded configuration | Delivered updates/s | Frame age p95 | Repeated frames at 30 fps |
| --- | ---: | ---: | ---: |
| 1280 × 720 runway | 37.78 | 70.5 ms | 0 / 2,705 |
| 1536 × 864 runway | 35.78 | 76.5 ms | 4 / 1,082 |
| Six sensors, 768 pixels wide | 28.56 sets | 93.1 ms | 180 / 2,706 |

Use the 720p lens for runway detail. For sky coverage, start with the six 180° stereographic views tilted up 17°. Every sampled sky direction fell inside at least three lenses geometrically. A full 737 spanned only about 20 pixels in the best view at the median of that pass. The two configurations were measured separately. See [methods, limitations and individual runs](docs/BENCHMARKS.md).

## What is modeled

The airport combines a local Cesium tileset, USGS elevation and imagery, lidar-derived buildings, modeled pavement and procedural vegetation. In hybrid mode a polygon cuts out the airport from the surrounding Google Photorealistic 3D Tiles. The nominal optical center is 29.18364° N, 81.04348° W at about 28.38 m MSL, including an assumed 6 m mast. The DA62 stands in for the requested DA52. Liveries, tree crowns, pavement, optical response and weather are approximations.

No paired recording from the physical rooftop was available. The imagery has **no field-validated claim of equivalence**. Use this testbed for simulation and engineering research only. Its geometry, trajectories and weather are unsuitable for navigation or operational decisions.

## Find the implementation

| Location | Purpose |
| --- | --- |
| [Sim](Sim) | Unreal project, Observatory map, local content, C++ runtime and GPU shaders |
| [Data](Data) · [SourceAssets](SourceAssets) | Georeference, rig, aircraft geometry, source notices, articulation and flight circuits |
| [Runtime guide](docs/RUNTIME.md) | Capture pipeline, coordinate conventions, HTTP and UDP controls, frame alignment |
| [Measurement tables](docs/metrics) | Native camera parameters, per-pass timings, geometry checks and recording inventories |
| [Repeat a recording](docs/RUNTIME.md#repeat-a-recorded-configuration) | Inspect the 13 saved configurations offline or record an individual pass |
| [Research reference](REFERENCE.md) | Earlier experiments, optional analysis tools and detailed API notes. Some paths refer to historical local outputs. |
| [Setup and verification](docs/SETUP.md) | Fresh checkout, checks, troubleshooting and recording archives |

Keep attribution visible in exported imagery. Review the [source and redistribution notes](docs/SOURCES.md) before sharing artifacts.
