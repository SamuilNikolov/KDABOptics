# Two rendered cameras at KDAB

**The view over the tower worked in daylight.** With a second virtual camera 250 m across the runway axis and 45 m higher, the A320neo landing produced 131 of 131 usable position estimates. The equal-height view lost the jet behind the tower. Extra report age still produced frequent false alarms even when triangulation worked.

[Aggregate results](metrics/pixel_pair.csv) · [Previous simulated second bearing](PAIR_MOTION.md) · [Real flight and clock audit](FLIGHT_RESEARCH.md)

## What changed

Eight pairs, 7,633 of 7,680 possible frames. Each pair consists of two separate 16 s offscreen Unreal replays of one deterministic circuit. Each pass used local KDAB scenery, one rectilinear 1280 × 720 view at a requested 30 Hz, calibrated camera metadata and JPEG quality 96. Camera A is the modeled MicaPlex position. Camera B is hypothetical. No physical site, survey, synchronized live hardware or streaming tiles were tested. Aim and timing were chosen to frame the planned pass. Weather is rendered separately for each replay.

Each camera gets an independent Guarded 811 tracker. The default rule selects the most observed track in the first seven seconds. Each tracker sees its images and realized calibration. The triangulator receives bearings, locations and times. Neither receives aircraft states or reports. A projected simulation reference is used afterward to flag possible mismatches. A detection must have the target as the closest visible reference and be within half a measured width or 8 pixels, whichever is larger. This is a proxy. Partial occlusion and reference-point offsets can also fail the check.

## What the camera measured

Daylight baseline using the estimated lower aircraft anchor and the [existing 10 Hz triangulation fit](PAIR_MOTION.md). Mean absolute errors use solved times only. Along and forward use the nominal 07L horizontal axis, including for the parallel DA62 pass. Up is relative to the scene datum. It differs from height above terrain and pressure altitude.

| Pass | Solved / 131 | Along | Cross | Up | Forward speed |
|---|---:|---:|---:|---:|---:|
| A320neo, equal height | 96 | 4.40 m | 0.72 m | 0.12 m | 6.48 m/s |
| A320neo, raised B | 131 | 2.94 m | 0.51 m | 0.45 m | 2.86 m/s |
| DA62, equal height | 131 | 0.66 m | 0.18 m | 0.31 m | 0.56 m/s |

For the raised jet pass, using box centers instead of the lower anchors increased up error to 5.45 m. Delaying B timestamps by 100 or 250 ms increased along error to 15.20 or 37.00 m. A 0.02° or 0.08° yaw error increased it to 10.68 or 44.72 m. Deliberately reversing the late B ray sequence still produced 108 fits, including 50 touching mismatched samples. No two-window comparison survived this reversal. These cases perturb extracted observations, without rerendering.

## Pairing under stress

The second camera sometimes tracked a different airplane. Three experimental alternatives share the original camera A selection.

- **Linked** keeps a B detection only if exactly one candidate at the same slot passes forward triangulation, ray separation and size consistency. The smaller apparent transverse extent at the inferred depth must exceed 65% of the larger one. This method uses the baseline 1.2 s lookahead.
- **Sparse** fits a quadratic directly to paired samples within ±2.2 s at native capture times. Four least-squares passes downweight large 3D errors. Each fit needs 32 pairs, one within 100 ms and eight more than 350 ms away on each side.
- **Guard** withholds that fit if the 90th percentile residual exceeds 15 m, speed exceeds 110 m/s, vertical speed exceeds 12 m/s or acceleration exceeds 10 m/s². These development thresholds reflect failures seen here. No operational detector changed.

| Scene | Baseline | Linked | Sparse | Guard | Guard along MAE |
|---|---:|---:|---:|---:|---:|
| Jet, low B, daylight | 96 | 5 | 13 | 6 | 0.55 m |
| Jet, low B, cold front | 85 | 29 | 37 | 12 | 2.35 m |
| Jet, raised B, daylight | 131 | 131 | 131 | 131 | 2.62 m |
| Jet, raised B, cold front | 0 | 78 | 105 | 44 | 4.22 m |
| Jet, raised B, backlight | 0 | 55 | 70 | 67 | 4.66 m |
| DA62, daylight | 131 | 131 | 131 | 131 | 0.65 m |
| DA62, cold front | 131 | 131 | 131 | 131 | 0.69 m |
| DA62, backlight | 131 | 131 | 131 | 131 | 2.00 m |

Each count is out of 131 overlapping query times. The sparse method on the obstructed daylight jet produced 182.95 m along MAE with seven suspect fits among 13. Guard removed those seven. Its very low error on the remaining six cannot justify a deployment claim. In the raised cold front, sparse achieved 9.64 m along MAE and 17 false controls out of 124 scored. Guard abstained on every two-window comparison. In DA62 backlight, camera A withheld the selected track's type in all 472 detections, and B called it a DA42 in 42 of 472. Geometry and classification need independent checks.

## Comparing to a 1 Hz stream

Each scene uses 256 seeded report histories shared across methods and across weather for the same aircraft. The [report recipe](PAIR_MOTION.md) includes timestamp offset, jitter, packet loss, correlated noise and two observation windows. Each history yields a control and two shifts of opposite sign. The shift must be detected in the right direction, have an error within 10 m and pass the association audit. False controls cross a 20 m threshold. Aged histories add 150–800 ms of hidden delay to the second window.

| Baseline daylight | Within 10 m / 512 shifts | False controls / scored | With hidden delay, within 10 m | With hidden delay, false controls |
|---|---:|---:|---:|---:|
| A320neo, raised B | 464 | 0 / 238 | 40 | 161 / 238 |
| DA62 | 480 | 0 / 246 | 82 | 123 / 246 |

A 0.6 s lag near 67 m/s moves a report about 40 m behind the aircraft. Accurate optical geometry alone cannot identify the cause. The local demonstration isolates this ambiguity with two ideal 1 Hz series and a change at 8 s. It omits packet noise, loss and clock correction. Displayed camera estimates use the baseline fit. Missing video slots are explicitly marked when held. Experiment counts come from the noisy study above.

## Reproduce

Use the existing project dependencies and built local Unreal player. Run each capture serially. Replace the scene and sky with the rows in the table using `arrival`, `raised`, `climb` and `high-noon`, `cold-front`, `backlight`. The missing low jet backlight combination was not run. Use a fresh take number for a retry. Guarded weights are local. The bundled classifier can exercise the pipeline with different predictions. Use the same profile at extraction and audit.

```
python -B -m airwatch.pixel_capture raised high-noon 1
python -B -m airwatch.pixel_tracks Results/PixelPair/pair/raised_high-noon_1
python -B -m airwatch.pixel_audit Results/pixel.csv Results/PixelPair/pair/raised_high-noon_1
python -B -m unittest airwatch.test_pixel_pair airwatch.test_report_timing
```

The audit accepts additional take directories. Empty denominators mean unavailable. Divide summed motion errors by solved counts. Per-camera mean processing milliseconds exclude rendering and decoding. Capture delivery, detection timing and two-camera live throughput are different measurements. This is one development circuit per aircraft, with shared simulation assets and repeated weather. A fresh path, independently timed footage and surveyed cameras are still needed.
