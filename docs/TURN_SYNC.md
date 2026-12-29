# Separating camera clock error from pointing error

**With one simulated camera 20 ms late and its yaw 0.01° high, calibrating both effects on other turns reduced mean position error from 16.74 m to 1.08 m on 3,546 matched estimates.** That result assumes the same offsets across flights. There were 4,800 scheduled checks and 1,254 still had no estimate.

[All scenarios and directions](metrics/turn_sync.csv) · [Calibration](../airwatch/turn_sync.py) · [Experiment](../airwatch/sync_study.py) · [Turn geometry](TURN_GEOMETRY.md)

## Why use several turns?

Two cameras and the aircraft define a plane at a common instant. A clock difference or an error in the direction of the second camera can push the second sightline out of that plane. In one short pass, the two effects can look almost identical. In the combined error case the absolute cosine between the two regression columns averaged 0.990 on single turns and 0.204 across the other aircraft. The differing directions of motion help distinguish the two effects.

The sensor simulation uses perfect correspondence, a 24° UHD pair, 0.5 px Gaussian measurement noise per axis, and the same ten turn intervals and six matched noise draws as the earlier geometry test. No detector, images or radio reports enter this experiment.

| Method with both errors | Accepted fits / 60 | Timing MAE (ms) | Position MAE (m) | Within 5 m / 4,800 | Errors ≥20 m |
|---|---:|---:|---:|---:|---:|
| Uncorrected | — | 20.00 | 16.74 | 312 | 1,200 |
| Estimate time on this turn | 60 | 15.87 | 4.21 | 2,107 | 0 |
| Estimate both on this turn | 50 | 15.59 | 3.85 | 2,454 | 0 |
| Estimate time on other aircraft | 60 | 2.45 | 11.09 | 1,146 | 244 |
| Estimate both on other aircraft | 60 | 0.48 | 1.08 | 3,520 | 0 |
| Supplied true calibration | — | 0 | 0.95 | 3,537 | 0 |

All six methods returned positions on the same 3,546 checks in this condition. A timing-only fit can absorb some of the heading error for one trajectory while getting the clock wrong. With yaw error alone, fitting just the clock on other aircraft increased mean error from 9.14 to 11.07 m. On clean inputs, fitting both parameters on a single turn increased mean error from 0.96 to 2.76 m, with 545 matched positions getting at least 5 m worse. Pooled joint calibration on clean inputs raised error to 1.08 m.

When 10% of pairs were randomly removed from the combined error case, pooled joint correction lost 284 of the 3,187 raw estimates. It needs both adjacent samples for fractional interpolation. On the 2,903 remaining matches the raw mean error was 16.73 m and corrected error was 1.21 m. Report losses here apply to camera observations, independent of any radio data.

## Design and limits

Each turn contributes 601 camera slots. Fit on slots 0–237 only. The regression takes the unit normal to the baseline and A's direction. Its dot products with the time derivative of B's ray and its yaw derivative give the two sensitivities. Solve least squares against the negative dot product with B's measured ray. Use a centered 0.4 s difference within the calibration data. Require at least 24 rows and full rank. Fall back to no correction when either estimate exceeds ±60 ms or ±0.05°. The time-only mode fixes the yaw adjustment to zero. Standard errors saved locally assume independent residuals and are diagnostic only.

Each pooled fit excludes **both** turns by the test aircraft. Its eight donor prefixes are treated as available from prior passes with the same rig errors. No true offset, path, position or ADS-B measurement enters any estimated fit. The known control uses both true offsets. Positive time offset means B is older, so sample B at a later recording time. Correct its bearing with a clockwise rotation about local up. This requires up to two additional exposures of buffering, about 67 ms at 30 Hz. Time interpolation changes noise and support. A corrected state keeps the timestamp of the original A exposure.

Reserve slots 238 onward for scoring and fit history. Score 80 states per turn and draw at slots 360, 363, …, 597. Use the four-second quadratic fit with identical optical checks for every method. Verify the original uncorrected states against the corresponding synchronized, delayed and yaw-only cases of the [prior experiment](TURN_GEOMETRY.md). These are favorable analytical conditions. Real registration error, imperfect matches, changes in camera timing and unknown station coordinates can all break the shared model.

## Reproduction

```powershell
python -B -m airwatch.sync_study Results/turn-sync.sqlite Results/turn_sync.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_turn_sync
```

Version 1 preserves 420 inputs and 2,520 method trials with code and circuit hashes, poses, seeds and sensor settings. Join by turn ID, scenario and draw. Donor IDs identify the turn prefixes. Each trial retains proposed and applied corrections, failure reason and signed scores. The aggregate includes fallbacks in timing and yaw MAE, with accepted-only error in separate columns. `paired_m` and `baseline_m` compare the same usable checks against raw in that scenario. `harm5` and `help5` count changes of at least 5 m in Euclidean error. Accuracy fields use available estimates and coverage includes all scheduled queries.

Local arrays are zlib-compressed, row-major and little-endian. Rays (2,601,3) and calibration equations (n,3) are float64. Input codes (2,601), point codes (363) and flags (80) are uint8. Truth and estimated states (80,2,3), rate (80) and metrics (80,7) are float32. See settings for codes and field order. Repeated draws, pooled fits and 10 Hz checks on overlapping windows share data. They do not provide independent flight counts. No live calibration changed.
