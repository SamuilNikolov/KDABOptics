# Learning warning thresholds from synchronized recordings

**The false alarms disappeared on the 13 evaluable moving-camera anchor tracks at the 95th-percentile threshold. So did the sensitivity to one- and three-frame camera delays.** The best result across all 30 landmark, feature and cutoff combinations on those moving recordings was one new alert for a one-frame delay. This diagnostic cannot establish that the cameras are synchronized.

[All held-out tests](metrics/heldout.csv) · [Signal features](../airwatch/heldout_alarm.py) · [Calibration and scoring](../airwatch/heldout_study.py) · [Previous nominal threshold test](PIXEL_WARNINGS.md)

## Keep the flight out of its calibration sample

Use the [same KDAB image detections](PIXEL_WARNINGS.md). Group by simulated aircraft and passage start time. Exclude **every** configuration, weather repeat and alternate rig from the test passage when learning its threshold. The 11 configurations represent nine such groups. For each held-out group use only synchronized, evaluable fixed Guarded controls from the other groups. The method estimates a threshold from the peak score in each donor recording. The repeated weather views still share a trajectory. No delayed experiment or target position sets the thresholds.

Compare each delayed track with its synchronized counterpart. Count a new warning only if both had a post-change opportunity and the control never crossed the threshold. This prevents early warnings or repeated alerts on a bad control from inflating sensitivity. The following results use original detector anchors and the higher observed 95th percentile. There were 55 scheduled fixed Guarded recordings, 39 with a score somewhere during monitoring and 37 with shared post-change opportunities.

| Fixed Guarded score | Control alarms | Quiet matched controls | New alarms at 33 ms | New alarms at 100 ms |
|---|---:|---:|---:|---:|
| Mean level over 45 exposures | 3 | 34 | 0 | 0 |
| Mean level over 15 exposures | 3 | 34 | 1 | 1 |
| Change from preceding 45 | 4 | 33 | 0 | 0 |
| Difference of successive changes | 4 | 33 | 0 | 0 |
| Change scaled by prior spread | 2 | 35 | 1 | 2 |

All five scores had 13 quiet matched moving Guarded controls and zero new alerts at either of these delays. The previously reported [position error increase](PIXEL_WARNINGS.md#one-frame-matters-to-location) still occurred. A clean warning display would give false reassurance. Independent camera timestamps and synchronization measurements remain necessary to evaluate timing on the roof.

## Reproduce

```powershell
python -B -m airwatch.heldout_study Results/pixel-warning.sqlite Results/heldout.sqlite Results/heldout.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_heldout_alarm
```

Use the recorded angle between the second camera's ray and the plane defined by the baseline and the first ray. Normalize by the nominal half-pixel scale. Each trailing window needs at least half its observations. Level scores use the absolute mean times the square root of count. Change compares the latest 15-exposure mean to the previous 45. The scaled variant divides by the preceding standard deviation with a floor of one normalized unit. Trend measures the absolute second difference of three consecutive 15-exposure means. Evaluate every 100 ms. A warning requires a score strictly greater than the fold-specific threshold.

The local version 1 archive retains 1,000 feature arrays, 3,750 cutoffs with donor IDs and 15,000 decisions. Traces have shape (5,86) and use zlib-compressed little-endian float64. Join by take, landmark and delay in exposure slots. Add feature and quantile for the decision, and omit delay when joining to cutoffs. A first tick of −2 means unavailable and −1 means no crossing. Nonnegative indices start at 6 s and the injected delay begins at index 20. Repeated cutoffs reuse the same tracks. No deployed threshold changed.
