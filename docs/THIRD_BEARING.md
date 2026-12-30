# A third bearing can suppress the comparison itself

**In 89 of 96 third-camera settings, no comparison survived the five-pixel replacement error.** At most three windows survived in any of the other seven settings. Some of those still gave false warnings. The third ray reduced exposure to a bad replacement by withholding data. That result cannot establish an improvement in the accuracy of available comparisons.

[All 4,032 aggregate rows](metrics/third_bearing.csv) · [Bearing geometry](../airwatch/third_bearing.py) · [Replay](../airwatch/third_bearing_study.py) · [Underlying two-camera experiment](SUBSTITUTION.md)

## One simulated approach in rain

Apply an extra check to the 47 newly recovered estimates on the A320neo pass with camera B moving. Keep all seven originally supported estimates. Unchanged B provided 91 usable windows out of 288, including 26 positive responses to a forward 25 m injection. Shifting the replacement in B by five pixels horizontally made 71 of the 91 windows warn at zero radio displacement.

The table uses one pixel of equivalent Gaussian noise per axis, synchronized observations and no extra missing rays. The extra-state counts repeat the same 47 timestamps over 96 paired noise schedules. The decisions use 96 simulated packet histories with three four-report windows per history.

| Separation from A | Original B, accepted / 4,512 | Original B, windows / 288 | Original B, correct +25 m | B shifted +5 px, accepted / 4,512 | B shifted +5 px, windows / 288 |
|---|---:|---:|---:|---:|---:|
| 30 m | 276 | 0 | 0 | 264 | 0 |
| 120 m | 1,005 | 0 | 0 | 417 | 0 |
| 400 m | 2,223 | 16 | 8 | 315 | 0 |
| 800 m | 2,722 | 56 | 38 | 262 | 0 |

At 400 m, a 20 ms unreported third-camera delay left seven unmodified windows, down from 16. At 100 ms none remained. Missing 25% of synchronized rays independently left seven windows. Point acceptance does not translate directly into radio coverage. Each interpolated report needs both optical endpoints and each window needs at least two valid reports. Selecting which reports survive can change the mean even for otherwise matched windows.

## Geometry and independence

* Reuse the two-camera detector and [recovery inputs](WITNESS_GATE.md) with all 21 replacement offsets, including zero, for both the moving and fixed trim control. The controls share one underlying flight. Camera C is **analytical**. No third camera was rendered or installed. Its location is the specified distance along the horizontal component of the right vector of camera A.
* Use simulation truth only to generate ideal third bearings and to score errors. Interpolate the truth for delays of 0, 20 and 100 ms. Add local tangent noise at 0, 1, 3 or 6 pixels divided by the recorded focal length in pixels. Pair the same random draws in each treatment. Simulate independent loss at 0% or 25%. This assumes the right aircraft, known calibration, an unobstructed view and no systematic pointing error.
* Take the ray from A through the existing stereo estimate. Compute its point of closest approach to the measured C ray. Reject a recovery if either depth is nonpositive, the sine of the intersection angle is below 0.005, or the required shift along the A ray exceeds 12 m. Withhold on missing C. The threshold is exploratory. The procedure does not refit the track, and a small depth change alone cannot validate a transverse error.
* Recompute the same simulated 1 Hz comparisons with transferred timing. Never change an originally supported two-camera position. Use the matched baseline columns to compare decisions only where support remains. Report coverage against all scheduled windows. No live setting changed.

## Reproduce

```powershell
python -B -m unittest airwatch.test_third_bearing
python -B -m airwatch.third_bearing_study Results/substitution.sqlite Results/witness-gate.sqlite Results/acquisition.sqlite Results/projective.sqlite Results/fixed/manifest.json Results/rotation/manifest.json Results/pixel-clock.sqlite Results/third-bearing.sqlite Results/third_bearing.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The version 1 archive stores the input fingerprints, camera metadata, seeded shared noise and loss arrays, and one trial per rig, offset, separation, uncertainty, time and loss setting. Unpack status as 96 × 131 bytes, reason as 96 × 12 bytes and outcomes as 6 × 288 bytes with the names in settings. Packet reason 7 denotes a comparison lost to the additional check. Other codes retain [the original meanings](../airwatch/pixel_clock.py). The parent archive contains the unchanged optical states. A separate audit reconciled all 4,032 trial masks, accepted and large-error counts, interpolation exclusions and window outcomes.
