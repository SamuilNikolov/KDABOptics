# Can spatial drift look like a clock error?

In [Clock845](CLOCK_AMBIGUITY.md) a 2 m/s sideways drift with synchronized timestamps produced 37 timing intervals excluding zero across 320 analytical stations with 3 m position noise over 30 s. Those fits allowed a constant position error. A changing discrepancy can resemble a clock offset when the aircraft turns. MotionClock867 asks how often a timing sign survives after admitting more forms of motion.

## Measurement

Each 5 Hz report is paired with a two-second fit to independent 30 Hz bearings. The estimate needs an additional second of imagery after the last report. Project the report onto the plane perpendicular to each bearing. Model the two residual components as a spatial discrepancy plus angular velocity times reported depth times a common timestamp offset. Positive timing means reported state ahead of optical time.

All four models include an unknown fixed east, north and up displacement. They differ in what else they allow.

| Model | Additional spatial freedom |
|---|---|
| Constant | None |
| World | Constant velocity error in east, north and up |
| Camera | Constant offset and linear growth in the two moving image directions |
| Combined | Both drift models |

Whitening uses a five-state recursion for three correlated report-error components and two shared angular offsets. Independent angular noise is added at each observation. The same linear transformation is applied to the measurements and all columns of the design matrix. Tests compare it with dense covariance whitening. This keeps the covariance state small even for the 451 reports in a 90-second fit.

Each model removes its spatial columns before computing a timing interval over ±250 ms. The remaining profile is quadratic to first order. The cost allowance and rejection for excessive scatter match Clock845. The envelope spans every retained interval. It releases a sign only when all retained models exclude zero on the same side. No surviving fit means abstention. An interval spanning the search domain indicates that these observations are uninformative about synchronization under the model. Even a narrow interval is conditional on the assumed trajectory family, camera geometry and noise.

## Experiment

MotionClock867 extends the same 320 development stations to 30, 60 and 90 seconds of uninterrupted analytical track history centered on the same point. Outer draws extend the stationary correlated report process in both directions. The central 30 s retain the original independent angular draws and common alignment. The constant model must reproduce the earlier timing limits and optimum within 0.1 microseconds for every shared, accepted 30 s case. The windows overlap and the five aircraft reuse synthetic circuit paths. No recognition, occlusion, radio timing, or identity inference is measured.

Two assumed position noise levels, 0.5 and 3 m, are matched to the simulated noise. Spatial changes include 25 m north, 10 m along travel at the midpoint, 150 m along each sightline, 25 m across each sightline and 2 m/s growth in either the east or instantaneous lateral direction. Growth crosses zero at the window midpoint. Signed 200 ms clock shifts occur alone or alongside northward change, lateral drift or eastward drift. A 450 ms shift deliberately lies outside the search domain. The sign alternates across draws.

A paired timing sign requires a valid, zero-compatible control with the same spatial change. Signed timing under a pure spatial change counts as a false sign. Coverage requires the true time error to lie inside a released interval. We retain rejected cases in the denominator. The envelope has no unique optimum. It reports width but no point error.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m airwatch.motion_clock_campaign "$r" "$r/MotionClock867" --until $until
python -m airwatch.motion_clock_report "$r" "$r/MotionClock867" --publish "$r/MotionClock867Tables"
python -m unittest airwatch.test_clock_motion
```

## Local rolling comparison

```powershell
$r = "Results/Recognition/weather"
python -m airwatch.motion_clock_stream --events "$r/AxisExample852/events.jsonl" --id S04 --duration 6
```

This adapter uses the [fixed-lag arrival queue](CLOCK_AMBIGUITY.md) at nominal 5 Hz. Set a duration of 6 to 90 seconds (default 30). A missing packet beyond the 300 ms limit, failed fit, new target track, epoch change or shifted eye resets support. Each row has the packet time and the later decision time. Ignore simulated flushes in live comparisons. Only estimated envelopes have a sign. Zero means unresolved and an absent sign means no estimate. Adjacent decisions overlap.

For the synthetic A320neo squall replay, all 80 CLI rows matched the in-memory comparator. At 6 seconds there were 39 complete windows. All ten accepted constant-model intervals matched the original solver. Admitting additional motion models yielded 18 accepted envelopes, all spanning the entire ±250 ms domain, and 21 rejected fits. This short pass contains abrupt spatial changes and provides no justified timing sign. At 30 seconds none of the 16 seconds of input could fill a window.

On this Windows CPU, seven in-memory 6-second-window replays took a median 96 ms **per 16-second clip** after image inference. Fifty repeated solves of one analytical turning track per duration took 1.05, 4.43, 8.87 and 12.66 ms at the 95th percentile for 6, 30, 60 and 90 seconds. These are solver-only times with single-threaded numerical libraries. Frame acquisition, waiting for future optical support and recognition are separate costs.

## Results

[115,200 analytical comparisons](metrics/motion_clock_867/summary.csv) include five model outputs per observation history. Each column below has 320 opportunities per row. Clock signs must have a verified quiet matched control in the simulation. Drift-only columns count false timing signs. All rows use a 200 ms timing change where applicable.

| Report noise | Duration | Model | Clock only, paired | Clock + lateral drift, paired | Lateral drift only, false | East drift only, false |
|---|---:|---|---:|---:|---:|---:|
| 3 m | 30 s | Constant | 17 | 10 | 37 | 19 |
| 3 m | 30 s | Envelope | 0 | 0 | 0 | 0 |
| 3 m | 90 s | Constant | 131 | 8 | 169 | 189 |
| 3 m | 90 s | Envelope | 7 | 1 | 0 | 0 |
| 0.5 m | 60 s | Envelope | 75 | 72 | 0 | 0 |
| 0.5 m | 90 s | Envelope | 165 | 152 | 0 | 0 |

Longer observation can reinforce a wrong explanation. With lateral drift and a real clock shift at 90 s and 3 m noise, the constant fit gave 85 correct and 85 reversed signs, and rejected 59 windows. Only eight correct signs had a quiet counterpart. The envelope retained all 320 windows but left 274 fully unresolved and released one correct sign. Under drift alone, it eliminated the observed false signs by allowing more explanations.

Even the 90 s envelope at 3 m noise gave 57 paired signs when the shift was 450 ms. All intervals necessarily missed that true value because the search ends at 250 ms. A sign is not a timing correction. The low-noise results assume both an exceptionally clean simulated feed and a matched noise model. Neither has been demonstrated at KDAB. Recheck with `python -m airwatch.check_motion_clock`.
