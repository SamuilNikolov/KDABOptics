# Can camera calibration imitate displacement?

**Yes.** On the [simulated 28.28 m rooftop pair](LIVE_PAIR.md), adding 0.02° to the assumed heading of camera B moved the median absolute along-runway position estimate by **22.4 m** relative to the original solution. The aircraft pixels stayed fixed. Of 180 baseline fits, 178 survived and 89 were more than 20 m from simulator truth. Nominally none exceeded 20 m. This is a geometric sensitivity test, without a radio fault or a validated field alarm.

[Geometry results](metrics/camera_geometry_replay.csv) · [Report timing results](metrics/optical_age_span.csv) · [Real camera assumptions](FLIGHT_RESEARCH.md)

## Same pixels, different calibration

The [recovery study](RESECTION.md) tests whether surveyed landmarks and a calibrated background image can correct these errors. It also checks a continuously changing lens.

The [1 Hz comparison](POSE_CONFOUNDS.md) reruns association during camera calibration changes and checks which apparent radio discrepancies remain after considering alternative camera geometries.

The [geometry replay](../airwatch/camera_geometry_replay.py) keeps the original stereo correspondences and initial fast-track selection. It repeats triangulation and the trailing two-second fit for each calibration change. Positions are compared to simulator truth at the image epoch. Truth enters only the audit. Samples are one second apart from 3 through 14 s, with overlapping support. The 20 simultaneous takes are repeated views of two trajectories. Of 240 opportunities, 180 have a supported baseline fit at the exact epoch. The table gives medians of absolute errors on retained fits. Dropped fits can change the population.

| Change to assumed calibration | Retained | Along position error | Along speed error | Vertical error | Along position change from nominal |
|---|---:|---:|---:|---:|---:|
| Original | 180 | 3.95 m | 2.78 m/s | 0.23 m | 0.00 m |
| B heading +0.02° | 178 | 20.09 m | 3.67 m/s | 0.14 m | 22.43 m |
| B heading −0.02° | 180 | 24.63 m | 2.46 m/s | 0.55 m | 22.08 m |
| B pitch +0.1° | 178 | 12.49 m | 2.71 m/s | 1.60 m | 10.27 m |
| B focal length +5% | 180 | 30.21 m | 10.40 m/s | 0.53 m | 36.08 m |
| B moved 1 m farther along baseline | 179 | 44.60 m | 3.53 m/s | 0.45 m | 47.38 m |
| Both cameras translated 5 m along runway | 180 | 7.17 m | 2.78 m/s | 0.23 m | 5.00 m |

On 29 separate [sequential pairs](PIXEL_PAIR.md), a +0.02° heading error changed the median along estimate by 3.03 m over 268 fits. Different baselines, ranges, aircraft and trajectories prevent attributing this difference to spacing alone. These experiments vary one parameter at a time. They do not bound unknown pan, zoom, stabilization, lens distortion or an unsurveyed camera in an online video.

## What the blue interval means in the demo

At receipt, the [display](../airwatch/optical_age_span.py) computes camera minus reported position along the runway. It subtracts the distance traveled at the current optical velocity for ages between zero and 0.8 s. The two endpoints advance in the image between reports for visualization only and expire after one second. The numerical comparison stays at the original epoch. Both endpoints must be visible. This convention is the reverse of the radio-minus-camera sign used in some earlier studies.

The KDAB demo replays two sequential views of a simulated A320neo. It starts fresh, switches to a genuinely 600 ms old position, then to a fresh position 120 m behind. The receiver gets no indication of the injected delay or shift. The display shows those scenario labels separately. The Portland footage has neither calibrated video UTC nor a verified measurement age. Its 99 m comparison belongs to one trial alignment.

The [replay](../airwatch/optical_span_trials.py) applies all six radio cases separately at every scheduled epoch. Every report arrives. Camera time is known and radio positions are otherwise exact. Simultaneous runs use the recorded 100 ms deadline and permit short optical holds, giving 183 supported positions of 240. The sequential runs use exact simultaneous slot numbers in separate passes, giving 268 of 348. No supported slot failed the target proximity audit. Of the 588 scheduled samples, 137 were unavailable.

| Report condition | Raw gap outside ±20 m | Entire timing interval outside ±20 m | Interval straddles a boundary |
|---|---:|---:|---:|
| Fresh | 6 | 6 | 366 |
| 600 ms old | 258 | 0 | 266 |
| 40 m behind | 445 | 79 | 371 |
| 40 m ahead | 451 | 451 | 0 |
| 120 m behind | 451 | 451 | 0 |
| 120 m ahead | 451 | 451 | 0 |

A stale position can resemble a backward shift. The opposite direction is easier under this one-sided age assumption. These are single-epoch comparisons with known correspondence after visual selection. The interval excludes camera calibration, acceleration, unmodeled timing and tracking errors. A residual cannot identify the cause. For a field test, measure the lens and camera position independently, use surveyed landmarks to establish orientation, record any zoom or stabilization changes and validate camera time independently of the reports being tested.

## Reproduce

Tests use the project environment. Full regeneration requires the same private capture directories, each containing a completion marker and either the simultaneous log or both extracted eye tracks.

```powershell
python -B -m unittest airwatch.test_camera_geometry_replay airwatch.test_optical_age_span
$pairs = Get-ChildItem Results/PixelPair/pair,Results/LivePairs -Directory | Sort-Object FullName | Select-Object -ExpandProperty FullName
python -B -m airwatch.camera_geometry_replay Results/geometry.csv @pairs
python -B -m airwatch.optical_span_trials Results/spans.csv @pairs
```
