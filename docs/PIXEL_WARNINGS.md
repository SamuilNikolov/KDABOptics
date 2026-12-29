# A stereo warning that failed on rendered aircraft

**The warning fired on every synchronized moving-camera recording with enough matched observations, 13 of 13.** It had raised just one warning in 60 steady analytical sequences. The two sets use different trajectories, optics and observation errors. The analytical threshold is unsuitable for these image tracks.

[Matched measurements](metrics/pixel_warning.csv) · [Diagnostic](../airwatch/pixel_warning.py) · [Detector replay](../airwatch/pixel_warning_study.py) · [Analytical comparison](SYNC_WARNINGS.md)

## First test the false alarms

Apply the previous 45-exposure, four-standard-error check to the original image anchors. The table counts recordings with at least one evaluable window anywhere in the 6–14.5 s monitoring interval. Empty windows and tracks without a calibration prefix are unavailable.

| Synchronized detector and rig | Scheduled | Nominal warnings / evaluable | Prefix-adjusted warnings / evaluable |
|---|---:|---:|---:|
| Moving Guarded | 15 | 13 / 13 | 13 / 13 |
| Fixed Guarded | 55 | 39 / 39 | 36 / 37 |
| Fixed Silhouette | 55 | 20 / 20 | 18 / 19 |

The nominal single-pair scale assumes half-pixel errors per eye, using the two recorded focal lengths. The prefix-adjusted version subtracts the median signed angle and expands the scale to at least 1.4826 times the median absolute deviation. It requires 60 matches after lock and before monitoring. Neither approach supplied a quiet comparison group for the original moving anchors. Repeated detector errors and view-dependent biases can violate the independent noise assumption. A high alarm count after injection cannot establish sensitivity here.

## One frame matters to location

Starting at 8 s, substitute the previous archived direction for the second camera's current direction. Keep calibration, detector histories, association and acquisition fixed. Measure the optical position with the same two-second line fit on current valid stereo pairs. Compare 3D error in metres over the same post-change states.

| Rig and detector | Landmark | Shared states | Lost states | Synchronized MAE | B older by 33.3 ms |
|---|---|---:|---:|---:|---:|
| Moving Guarded | Anchor | 843 | 0 | 3.20 | 4.37 |
| Moving Guarded | Learned offset | 843 | 0 | 2.58 | 3.17 |
| Fixed Guarded | Anchor | 2,303 | 32 | 3.31 | 4.48 |
| Fixed Guarded | Learned offset | 2,303 | 32 | 2.47 | 3.08 |
| Fixed Silhouette | Anchor | 1,190 | 15 | 5.70 | 7.98 |
| Fixed Silhouette | Learned offset | 1,190 | 15 | 3.71 | 5.30 |

The 15 moving recordings scheduled 990 post-change queries. With the original anchor the one-frame delay increased errors of at least 20 m from six to 26. Three frames of delay left 123 large errors. The learned image offset reduced the one-frame count to eight but did not solve the timing warning. These are simulated camera discrepancies before any comparison to radio positions.

## Reproduce and interpret

```powershell
python -B -m airwatch.pixel_warning_study Results/cue-direction.sqlite Results/frozen-pairs.sqlite Results/anchor-study.sqlite Results/rotating-anchor.sqlite Results/vectors.sqlite Results/pixel-warning.sqlite --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m airwatch.pixel_warning_report Results/pixel-warning.sqlite Results/pixel_warning.csv
python -B -m unittest airwatch.test_pixel_warning
```

Use the same registered detections, camera models and held-out offset folds as the [reference-point study](ROTATING_ANCHOR.md). The detector input fields are the anchor, box center, width and height. Target proximity, visibility flags and trajectory truth do not enter warning or fit decisions. The scorer reads trajectory positions only after all results have been frozen. The delay is applied to selected image measurements, so this tests alignment after matching. It does not model how loss of synchronization during initial detection or pairing would affect acquisition. The offset landmark here is the learned image correction before triangulation, without the later 4 m 3D cap.

The local version 1 archive links by take ID, landmark, delay in 30 Hz slots and warning rule. Each take retains source grouping and original IDs. Recordings overlap between rigs and share nine aircraft and start-time combinations across 11 configurations. Use the 125 recording and detector rows as repeated comparisons. Arrays are compressed little-endian row-major. Rays (2,480,3), angles (480), estimates (86,2,3) and scores for the warning (86) use float64. Fit codes, sample counts and alarm flags (86) use uint8. The separate error metrics (86,11) use float32 and follow the settings order. Null diagnostic arrays indicate an inadequate prefix.

In the CSV, `usable` requires a score after 8 s. `any_warning` spans the entire monitoring interval and can exceed this count. `early` and `late` split first alerts. `quiet_control` requires no warning at any time in the synchronized recording and a shared post-step scoring opportunity. `new_warning` counts only this group. Use `paired_m` and `prior_m` for matched position errors. No live alarm was enabled.
