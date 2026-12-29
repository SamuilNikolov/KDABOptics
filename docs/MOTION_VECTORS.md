# Full optical position and motion on the KDAB replay

**The stereo estimate was within 5 m in 1,346 of 1,965 scheduled checks (68.5%).** On the 1,601 checks that returned a state, the mean 3D position error was 3.04 m. The worst miss was 46.22 m. The most important failure occurred on the raised-camera A320neo approach in rain, where the system returned only seven states in 131 opportunities.

[All scheduled outcomes](metrics/motion_yield.csv) · [Matched errors and tails](metrics/motion_vectors.csv) · [Scoring](../airwatch/vector_errors.py) · [Rebuilt trajectories](../airwatch/vector_study.py) · [Coverage analysis](../airwatch/vector_yield.py)

## Separate accuracy from availability

The headline uses the [rotating and zooming second view](PROJECTIVE_REPLAY.md), Guarded detector and [4 m correction cap](ROTATING_ANCHOR.md). The camera center stays fixed. There are 131 opportunities at 10 Hz for each of five passages under three skies. Image detections drive the estimates. Neither simulated ADS-B positions nor simulation labels enter the trajectory fit. The scores are offline and exclude delivery deadlines.

| Weather | Supported / 655 | Under 5 m | Under 10 m | Mean 3D miss on supported | Mean absolute ground speed error |
|---|---:|---:|---:|---:|---:|
| Midday | 606 | 483 | 569 | 3.52 m | 1.67 m/s |
| Cold-front rain | 500 | 480 | 495 | 1.93 m | 1.10 m/s |
| Sunset | 495 | 383 | 412 | 3.58 m | 1.24 m/s |

Rain appears strongest by conditional position error. It lost most of the difficult A320neo approach. Of its 131 checks on this passage, seven were before lock, 100 lacked enough matches, 17 failed the fit and seven returned estimates. Three of those seven were at least 20 m wrong and all three had **61 matches** in the trailing two seconds. Requiring more matches cannot screen them out. Midday returned 124 states and sunset four on the same approach. Across all 15 recordings the 364 missing outcomes comprised 109 before lock, 209 sparse, 39 rejected fits and seven missing exposures.

## Compare the same exposures

These columns use the **1,600** positions supported by all seven [point choices](CUE_DIRECTION.md), including the original. One check with a 45.31 m error under the cap drops out of this comparison because another method could not return a fit. The 46.22 m worst miss remains.

| Image reference | Mean 3D miss | 95th percentile | Height MAE | Ground speed MAE | Climb MAE | Track MAE |
|---|---:|---:|---:|---:|---:|---:|
| Original | 3.44 m | 16.00 m | 0.30 m | 1.35 m/s | 0.20 m/s | 0.212° |
| Capped offset | 3.02 m | 12.39 m | 0.33 m | 1.34 m/s | 0.20 m/s | 0.213° |
| Box center x | 3.01 m | 12.75 m | 0.30 m | 1.25 m/s | 0.20 m/s | 0.181° |
| Blend | 2.89 m | 12.33 m | 0.31 m | 1.27 m/s | 0.20 m/s | 0.192° |

The blend improved 3D position while the earlier 1 Hz displacement comparison favored the capped offset. With the same correction on 1,473 checks common to fixed and rotating processing, mean 3D miss was 3.04 and 3.01 m respectively. The available counts differed by 127, so a conditional comparison alone misses the main change.

The fixed-view model comparison uses 55 recording pairs covering nine passages through 11 configurations and five skies. Some camera configurations show the same passage. With capped corrections Guarded returned 4,542 states and Silhouette 2,355 of 7,205 scheduled. On the 2,276 common checks Guarded gave a smaller mean 3D miss (3.67 versus 4.48 m). Silhouette gave smaller height error (0.34 versus 0.52 m) and slightly smaller ground speed error (2.16 versus 2.22 m/s).

## A weak test of orientation

Motion yields ground track and flight-path angle. Determining body heading, pitch and roll would require other evidence. Every reference track in this sample is near one of two parallel runway courses, 65.14° or 65.22°. Simply predicting the 07L course on every supported rotating-camera check gave **0.058°** mean absolute error, better than the capped optical estimate at **0.215°**. These clips cannot establish performance on turns. The constant-course diagnostic uses a predefined runway direction and no images.

Height here is up in local east, north, up coordinates. Reference velocity uses simulated positions 50 ms on either side of each scoring epoch. The estimator uses a causal two-second window and has no future images. Ground speed is the horizontal velocity norm. The velocity error norm includes all three directions. Track differences wrap to [−180°, 180°). Flight-path angle uses vertical over horizontal speed. If either ground speed is under 8 m/s, leave both angles unscored. No available estimate in this replay triggered this guard.

## Reproduce

Use the local KD-451 archive and a future UTC deadline.

```powershell
python -B -m airwatch.vector_study Results/cue-direction.sqlite Results/vectors.sqlite Results/motion_vectors.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m airwatch.vector_yield Results/vectors.sqlite Results/motion_yield.csv
python -B -m unittest airwatch.test_vector_errors
```

The version 1 database retains 114,625 scheduled method checks, including 59,488 with vectors. An independent scalar calculation verified all supported position and velocity norms, wrapped tracks and climb rates. Join `results` to `targets` by config and tick and to the input `epochs` by id, method and tick. Use the recording source and tick for paired treatment comparisons. Preserve the passage and seed groups when resampling. Adjacent checks share most of their input images. Fixed and rotating replays reuse recordings. Counts cannot be treated as independent flights.

The yield table covers each method's own valid estimates and the full schedule. The matched table uses all seven point methods within each individual rig and detector, and just original and capped estimates in the rig and detector comparisons. Position and velocity norms are nonnegative mean distances. Component errors are estimate minus reference, summarized as absolute errors. Percentiles use linear interpolation. Failed fits remain missing. Rows grouped by configuration and by sky overlap.
