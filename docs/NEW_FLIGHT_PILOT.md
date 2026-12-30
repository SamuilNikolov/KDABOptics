# New motion pilot at the simulated MicaPlex camera

**One simulated A320neo was tracked throughout the scoring interval, but neither optical profile identified its type correctly.** The 420 retained Guarded observations all called it a DA42. Silhouette returned DA42 on 216 exposures and withheld a type on 204. The apparent stability of a track or type decision does not establish aircraft identity.

This was a development pilot to check the [new acquisition method](NEW_FLIGHT_PLAN.md). It is excluded from independent evaluation. All report draws reuse one rendered flight. We examined the tracking output before running the report comparison. No detection settings were changed. The packet treatments are exploratory.

The [width audit](PILOT_ENVELOPE.md) found that Guarded overestimated the projected jet width on every retained frame. The estimated widths exceeded the initial threshold for releasing a type even though the projected widths fell below it.

## Acquisition and optical check

The local offscreen renderer produced 480 frames of a 16-second descending turn. The horizontal speed was 73.5 m/s, vertical rate −2.35 m/s and yaw rate 0.32°/s. A fixed 18.5° camera covered the entire flight from the simulated research park roof. The course axis made an angle of 26.2° to 44.7° with the line of sight. The original development panel covered a [much narrower angular range](PROJECTION_GEOMETRY.md). Many other conditions also changed, so this pilot cannot isolate a viewpoint effect.

* The realized origin stayed at least 173 pixels inside the image. No other controlled aircraft origin entered it. Visual inspection of the first, middle and last images showed one small jet moving from right to left above the runway. The local background has visible terrain and foliage artifacts. We did not establish field realism.
* Every retained frame matched its intended simulation clock and actor override. The maximum difference between commanded and recorded position was under 0.001 m and the largest attitude component difference was under 0.016°. These are simulator consistency checks. The realized path stayed at least 157 m from the same aircraft's default circuit, using a conservative bound on the two piecewise linear paths. We subtracted half the longest step of each path from the minimum distance between their sampled vertices.
* Capturing 16 seconds of imagery took 59.1 seconds after stream startup. This procedure checks two acknowledgments per pose. It is an offline data generator. The stored simulation epochs drive replay and the elapsed acquisition time is recorded separately.
* Both profiles selected one track with 52 observations during the two-second opening period. Median anchor errors were 2.98 pixels for Guarded and 5.45 pixels for Silhouette. These errors use the realized simulated origin only after optical inference. No class, simulator label or projected report chose the optical track.

## What happens when the report time is wrong?

The table shows Guarded warnings out of 281 usable four-report windows for each treatment. Seven of the 288 scheduled windows had insufficient support. A warning means the magnitude of the mean report-minus-anchor vector reached five scaled image units. A positive along-track displacement is forward. Right is relative to the course of the simulated aircraft.

| Assumed vs simulated report age | Unshifted | 25 m behind | 25 m forward | 25 m left | 25 m right |
|---|---:|---:|---:|---:|---:|
| Assume 500 ms, simulate 500 ms | 0 | 87 | 219 | 270 | 281 |
| Assume 500 ms, simulate 600 ms | 0 | 193 | 90 | 280 | 276 |
| Use receipt time, simulate 500 ms | 254 | 281 | 2 | 281 | 1 |

An extra 100 ms of unreported latency corresponds to 7.35 m of travel at the pilot speed. It changed forward warnings from 219 to 90 and rearward warnings from 87 to 193. No unshifted window warned under either of these two corrections. Using receipt time directly produced 254 unshifted warnings. Adding a 25 m forward displacement then cleared 252 of those warnings. A shift can partially cancel a time error. These numbers characterize one path, camera, model and noise realization. They cannot establish operational rates or the cause of an observed discrepancy.

[All pilot comparisons](metrics/flight_pilot.csv) use the same 96 schedules of 12 reports at 1 Hz with 15% independent loss, uniform ±50 ms jitter on top of the simulated age and the [existing correlated position noise](REPORT_PROJECTION.md). The seed is 497435. Report positions were interpolated from the recorded 30 Hz path. The current horizontal course set the direction of the test shift. We compared the unchanged and displaced reports using the same optical exposures, loss draws and errors. The pilot uses a specified age correction. It does not estimate delay from reference traffic.

The next test should reserve new trajectories before inference. It should report geometric agreement and type reliability separately and preserve wrong confident calls. The pilot supplies no evidence that one can identify an aircraft by type or estimate the magnitude of an arbitrary 3D error from one camera.

## Reproduction on a local installation

The [capture](../airwatch/flight_pilot.py) requires a compiled project and local scenery. Use fresh private destinations and a future UTC deadline at least 14 minutes away. The pilot retains camera-only inputs separately from the simulator records. The [inference command](../airwatch/flight_inference.py) reads only those camera inputs and the detector configuration. The [evaluator](../airwatch/flight_pilot_score.py) checks their hashes and joins the reference after selection.

```powershell
python -B -m unittest airwatch.test_novel_motion airwatch.test_flight_pilot_check airwatch.test_flight_pilot_score
python -B -m airwatch.flight_pilot Results/Pilot --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m airwatch.flight_pilot_check Results/Pilot
python -B -m airwatch.flight_inference Results/Pilot/optical Results/detections.zlib --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m airwatch.flight_pilot_score Results/Pilot Results/detections.zlib Results/comparisons.npz Results/flight_pilot.csv
```

The local archive preserves the original detections, timestamps, realized states, calibration, injected reports, matching reasons, masks, residual vectors, seeds and provenance. An independent pinhole calculation verified the four-report masks and warning transitions for all 8,640 scheduled decisions across the two profiles, three timing conditions and five displacements. Only the aggregate comparisons are published.
