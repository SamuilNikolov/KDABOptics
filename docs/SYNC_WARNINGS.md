# What a stereo timing warning can and cannot tell us

**A 1.5 s consistency check caught a 20 ms clock reset in 52 of 60 simulated sequences when the reset occurred two seconds into scoring.** The median warning arrived 0.8 s after the change on those 52. The same check fired on 51 of 60 yaw-only changes. Interpret it as a geometry warning. It cannot identify a clock fault or establish a radio discrepancy.

[Warning and position outcomes](metrics/warning.csv) · [Recovery after large errors](metrics/warning_recovery.csv) · [Diagnostic](../airwatch/sync_warning.py) · [Replay](../airwatch/warning_study.py) · [Previous refresh test](REFRESH_TURN.md)

## Clock steps, loss and competing causes

The table uses a 45-exposure trailing window and a threshold of four nominal standard errors. It uses the original calibrated pair until the first alert. Times are measured at the image epoch. A positive delay correction needs up to two extra camera exposures of buffering. No processing overhead is included.

| Scenario | Alert before step | First alert at or after step | No alert | Within 1 s | Median delay on detections |
|---|---:|---:|---:|---:|---:|
| Clock step at 0 s | 0 | 59 | 1 | 35 | 0.9 s |
| Clock step at 2 s | 0 | 52 | 8 | 29 | 0.8 s |
| Clock step at 4 s | 1 | 43 | 16 | 28 | 0.7 s |
| 10% pair loss, step at 0 s | 0 | 53 | 7 | 32 | 0.8 s |
| 10% pair loss, step at 2 s | 0 | 47 | 13 | 29 | 0.7 s |
| 10% pair loss, step at 4 s | 1 | 39 | 20 | 30 | 0.6 s |
| Yaw reset alone at 2 s | 0 | 51 | 9 | 7 | 1.5 s |

With stable calibration the rule fired on one of 60 sequences in eight seconds. It also fired once with 10% loss and no timing change. Reducing the threshold to three produced 13 alerts on the stable complete set. With four and a shorter 15-exposure window, a reset at two seconds triggered only 38 of 60, with a median delay of 0.35 s among those detected. Later resets have less remaining observation time and different geometry.

## Is it worth withholding positions?

The following cases share the 2 s reset, 60 sequences and 3,600 post-change checks. After an alert the detector switches once to the existing two-second clock refresh, optionally withholding positions during that transition. All motion fits retain four seconds of optical history.

| Policy | Available | Within 5 m | Errors ≥20 m | Sequences with ≥20 m error | Recovered after first large miss |
|---|---:|---:|---:|---:|---:|
| Reuse old calibration | 2,551 | 291 | 733 | 22 | 0 / 22 |
| Always refresh | 2,522 | 1,671 | 124 | 13 | 12 / 13 |
| Switch on warning | 2,522 | 1,432 | 182 | 21 | 16 / 21 |
| Hold 1 s on warning | 2,100 | 1,236 | 108 | 20 | 15 / 20 |
| Hold 2 s on warning | 1,708 | 928 | 108 | 20 | 14 / 20 |

The 108 large errors remaining after a one-second hold occurred before the warning or on sequences with no warning. The extra second of suppression lost 308 more positions within 5 m and prevented no additional large errors. Always refreshing did better on accurate coverage during the reset, but on steady inputs it delivered 3,039 checks within 5 m versus 3,520 from the prior calibration. A policy that seems best on changed inputs can hurt unchanged ones.

Recovery in the last column requires two consecutive available positions within 5 m after a first error of at least 20 m. Among the 12 recovered sequences under continuous refresh the median delay from the first large error was 2.1 s. Censored sequences stay separate. An early accurate sample after onset can precede a later error, so use the recovery table for this question.

## How to reproduce

```powershell
python -B -m airwatch.warning_study Results/turn-sync.sqlite Results/refresh-turn.sqlite Results/warning.sqlite Results/warning.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m airwatch.warning_recovery Results/warning.sqlite Results/warning_recovery.csv
python -B -m unittest airwatch.test_sync_warning
```

Use the same ten simulated turns, six matched noise draws, ideal association, 24° UHD sensors and held-out calibration from [the synchronization study](TURN_SYNC.md). Apply a step by taking the earlier rays from the 20 ms delayed and 0.01° yaw-biased pair, then replacing B's measurements with the synchronized case retaining the same yaw. The yaw-only reset keeps the delay. Loss masks are shared across onset times.

For each image pair, the first sightline and the baseline define a plane. Compute the signed angle from the corrected second ray to that plane. Sum recent angles and divide by the square root of the observed count and a nominal single-pair scale of √2 × 0.5 px divided by focal length in pixels. Require at least half the window. These are heuristic thresholds. Projection, interpolation and shared calibration affect the variance. The method has no input indicating when or whether a change will occur.

The version 1 archive preserves angles, scores, sample counts, warning bits, both motion states, fit codes, metrics, camera settings and donor links. Join by turn, draw and scenario, then method. Angles (601) and scores (80) are compressed little-endian float64. Counts, alarms and statuses (80) are uint8. State (80,2,3) and error (80,7) arrays are float32. `switch` reconstructs each decision from the alarm vector. Condition metadata supplies the onset and loss treatment. Recovery summaries use the saved float32 errors. The main CSV's `recovered` and `second_accurate_s` measure an accurate pair from onset, regardless of whether a large miss occurred. Its steady rows use the entire interval and any alert is a false warning. Repeats and onset variants share the same ten turns. These are analytical rays. Image-derived bearing errors require a separate transfer check.
