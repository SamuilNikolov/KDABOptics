# Comparing an optical direction at the actual report time

A 5 Hz report usually falls between two camera frames. Comparing it to the first available later frame introduces a geometric error even with synchronized clocks. The [clock test](EXPOSURE_CLOCK.md) checks time references separately. Here we know both timestamps and test whether we can reduce the remaining error without waiting for another exposure.

## Protocol

Use the 24 archived Cadence836 synthetic camera clips with all 12 original jittered schedules. Keep the first exposure at or after each report and the existing 65 ms maximum delay. Make independent predictions on **each detected optical track** before consulting the report position, true target, weather, model class or reference path. Use only the report time, current observations and past optical history.

1. **Current.** Use the direction at the first available exposure unchanged.
2. **Pair.** Interpolate two adjacent directions at the report time and normalize to unit length. Require the same track, origin and a frame gap of at most 65 ms. Otherwise retain Current.
3. **Five.** Fit a line in time to each of the three direction components over the latest five consecutive observations. Evaluate at the report time and normalize. Require the same adjacent pair, no changes of track or origin, no gap over 65 ms and a span of at most 180 ms. Otherwise retain Pair, including its fallback.

For evaluation, identify the primary target using the existing offline matches at the current exposure. Inspect the historical identities used by each estimate. Exclude candidates with unknown or wrong identity in their contributing history from the paired error analysis and count the exclusions. Do not replace a failed match with another observation. Keep all 23,040 scheduled opportunities for coverage. Compare the perpendicular distance from the **true** target location at the report time to each estimated line of sight. This is an optical error at reference distance. It does not include noise on reported positions.

Show the paired errors, fractions within one metre, fallback frequency and changes from Current. Separate the four DA42 and DA62 departure and landing paths in each weather from the other clips. The same images and trajectories appear repeatedly. This development study cannot isolate a weather effect, validate identity acquisition, or show that a position alert will improve. It tests only the optical input to a possible future comparison.

## Measured result

**Keep the current exposure for the receiver baseline.** Interpolation increased the measured optical error in these recordings. Out of 23,040 scheduled comparisons, 402 had no match at the current frame, 12 had unverified earlier support and none exceeded the 65 ms age limit. The table uses the remaining 22,626 measurements for the error quantiles. There were 22,477 eligible pairs and 22,074 eligible five-frame fits. Both alternatives retain their fallbacks.

| Method | Median | 95th percentile | Within 1 m | Gained | Lost |
|---|---:|---:|---:|---:|---:|
| Current | 0.276 m | 0.858 m | 22,086 | — | — |
| Pair | 0.325 m | 0.930 m | 21,841 | 59 | 304 |
| Five | 0.323 m | 0.920 m | 21,879 | 89 | 296 |

The B739 accounted for 218 of the net loss of 245 with Pair. All four B739 clips lost more one-metre successes than they gained. For the two Diamonds, the following comparison holds aircraft type and direction of travel balanced, with 3,840 scheduled opportunities per weather group.

| Weather | Missing or unverified | Current p95 | Pair p95 | Five p95 |
|---|---:|---:|---:|---:|
| Light | 49 | 0.628 m | 0.715 m | 0.702 m |
| Heavy | 97 | 0.493 m | 0.576 m | 0.559 m |
| Squall | 83 | 0.659 m | 0.730 m | 0.716 m |

Heavy rain had the most excluded samples and the smallest measured p95 among the survivors. That combination illustrates the danger of comparing error only on matched frames. Measurement timing and camera sampling differ across clips. These results cannot establish that rain improves accuracy.

## Reproduction

Run `python -m airwatch.exposure_pair_report` with standard Python to rebuild the [summary](metrics/exposure_923/summary.csv) from [packet errors](metrics/exposure_923/errors.csv) and verify the file hashes and 24-clip inventory. The table records error rounded to the nearest millimetre and uses nearest-rank quantiles. Rows with failed support omit errors. Use `python -m unittest airwatch.test_exposure_pair` to check interpolation and fallback behavior. To regenerate from archived observations, use the original research environment and a new path.

```sh
python -m airwatch.exposure_pair_report --source Results/Recognition/weather/Cadence836 --publish Results/ExposureAudit
```

## Why the later frame can look better

A [secondary diagnostic](metrics/balance_924/summary.csv) used simulator truth twice on the **same measured ray**. First project the true position at frame time relative to the camera onto the plane perpendicular to the measured ray, giving error vector e. Then project the difference between the earlier report-time position and that frame-time position onto the same plane, giving m. The squared error of Current equals |e|² + |m|² + 2 e·m.

Across the 22,626 verified opportunities these terms averaged **0.2290 + 0.0177 − 0.0589 = 0.1878 m²**. In 18,199 cases, evaluating the ray against the earlier position actually reduced the error. For B739, 220 observations crossed into the one-metre band and none crossed out when changing the reference from exposure time to report time. This is a different comparison from interpolating two rays in the earlier table.

Part of the apparent benefit comes from errors canceling. This calculation cannot distinguish timing bias, the location of the detected point on the airframe, or the effects of the optical tracker. In particular, the [optical direction](../airwatch/geometry.py) already uses a recent fit to the image anchors. The result gives no reason to intentionally offset a camera clock. Check the synchronization and the 3D point represented by the image anchor on independent data.

Run `python -m airwatch.exposure_balance` to check the decomposition, source counts and pooled results. To reconstruct from the original data, add `--source Results/Recognition/weather/Cadence836 --publish Results/BalanceAudit` with a fresh destination. Run `python -m unittest airwatch.test_exposure_balance` for exact cancellation and orthogonal examples.
