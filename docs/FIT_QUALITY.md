# Can the cameras flag their own unreliable positions?

**A 10 m scatter limit rejected all three large errors in the rainy approach and kept every moving-view estimate that was within 10 m.** The same limit still passed 18 of 22 large errors on fixed Guarded views and all 53 on Silhouette. A clean track can be biased.

[All limits, passages and skies](metrics/fit_quality.csv) · [Causal checks](../airwatch/fit_consistency.py) · [Reconstruction](../airwatch/consistency_study.py) · [Position and coverage audit](MOTION_VECTORS.md)

## What failed on the approach

The [rotating and zooming second camera](ROTATING_ANCHOR.md) returned only seven states on 131 checks of the raised A320neo view in cold-front rain. The three misses of at least 20 m all had 61 stereo points in the two-second window. Their 90th-percentile distances to the fitted line were 14.29–14.79 m, just below the original 15 m rejection limit.

A 10 m limit retained **two** states. Both were within 10 m. The remaining 129 scheduled queries had no usable estimate under this rule. This is a way to withhold bad positions. It does nothing to recover the aircraft during the gap.

The largest miss was 46.22 m. A line fitted to only the most recent second gave an endpoint just 0.4 m from the original two-second estimate. Checking agreement between those endpoints alone would have passed both. Fitting the older second separately gave a 44 m disagreement with the recent endpoint. The two overlapping estimates share a substantial part of the same error.

## Hold the underlying states fixed

Rebuild the [4 m capped reference points](BOUNDED_ANCHOR.md) and the original two-second causal line fit. Verify each of the 8,498 supported states before testing each screen. Neither aircraft truth nor transmitted positions are available to the checks. A screen may retain or withhold the existing estimate. Missing states remain missing.

| Detector and motion | Screen | Retained / originally available | ≥20 m errors still present | Lost estimates within 5 m | Recordings losing every estimate |
|---|---|---:|---:|---:|---:|
| Guarded, moving | Scatter 10 m | 1,596 / 1,601 | 0 / 3 | 0 | 0 |
| Guarded, moving | Forecast 10 m | 1,571 / 1,601 | 0 / 3 | 14 | 0 |
| Guarded, moving | Recent 5 m | 1,568 / 1,601 | 1 / 3 | 16 | 0 |
| Guarded, fixed | Scatter 10 m | 4,528 / 4,542 | 18 / 22 | 2 | 2 |
| Guarded, fixed | Scatter 5 m | 4,001 / 4,542 | 0 / 22 | 241 | 9 |
| Guarded, fixed | Forecast 10 m | 4,457 / 4,542 | 10 / 22 | 25 | 1 |
| Silhouette, fixed | Scatter 10 m | 2,346 / 2,355 | 53 / 53 | 3 | 0 |
| Silhouette, fixed | Scatter 5 m | 1,671 / 2,355 | 7 / 53 | 197 | 2 |

These are development comparisons. The moving set reuses 15 of the fixed set's 55 sources. Time samples are correlated. The rainy failure motivated this test and is included in the table. Excluding all raised views left no large moving-camera errors to challenge the screen. On the remaining fixed Guarded checks the same 10 m scatter limit caught just one of 11 large errors. No production setting changed.

## Quality measures

Use only pairs already observed at the 10 Hz query. Each limit is tested at 3, 5 and 10 metres. Reject strictly above the limit or when the feature lacks support.

* **Scatter** uses the 90th percentile of the distances of 3D measurements from the original fitted line.
* **Forecast** fits the history older than half a second, requiring 12 points spanning at least 0.75 s. Compare its predictions with at least five points in the latest half-second, using the median 3D distance.
* **Recent** compares the original position with a line fit over the last second. **Split** compares the current positions predicted separately by the two halves of the window. Each required half needs eight points spanning 0.5 s.
* **Combined** requires both scatter and forecast to pass. A short history is reported separately.

## Reproduce locally

```powershell
python -B -m airwatch.consistency_study Results/cue-direction.sqlite Results/vectors.sqlite Results/quality.sqlite Results/fit_quality.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_fit_consistency
```

The version 1 database preserves all 16,375 scheduled queries, including missing outcomes. Join `results` on take id and tick to the KD-451 and KD-469 inputs with method `cap4`. The `rules` metadata array gives bit order starting at zero in `keep_mask` and `short_mask`. On an originally available state a clear bit in both masks means inconsistency. On a missing state inspect the original status. Mean errors use retained positions and are sensitive to selective rejection.

The original estimator first restricts to 60 frame intervals by integer slot and then applies a second two-second cutoff in floating point. On 538 supported checks the second cutoff excluded the first boundary sample. The audit preserves this behavior for exact reproduction and stores both the source count `n` and actual count `used`. Report maximum gap increases in 100 ms ticks, including startup and trailing gaps. The omitted and retained groups must sum to the original supported count under each rule.
