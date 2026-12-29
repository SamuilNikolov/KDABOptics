# Interpolate an earlier camera state or project backward?

**Looking up the earlier camera path recovered 269 measurements that the latest-frame method missed. It also lost 113.** With independent timestamps on every report, projecting the latest optical position backward gave slightly smaller mean position, height and speed errors on the 19,102 comparisons both supported.

[All paired results](metrics/epoch_path.csv) · [Optical methods](../airwatch/epoch_path.py) · [Experiment](../airwatch/epoch_path_study.py) · [Parent schedule](ROLLING_EVIDENCE.md)

## Hold the radio report fixed

Use the seven post-change opportunities in every continuous history with no added displacement. They include 500 ms of unreported age. There are 26,880 scheduled reports and 4,350 losses. Each radio position is compared with an estimate made solely from camera states and timestamps. Simulation truth enters the scorer. The camera path is the causal 10 Hz estimate with the 4 m point correction. Compare two ways to handle the estimated radio source time.

* **Projection** uses the latest completed state selected by the receiver deadline. Use the fitted velocity to carry that position back to the reported epoch. Evaluate both endpoints of the uncertainty interval.
* **Path** looks up the camera samples around the source epoch. Interpolate position and velocity linearly. Include the position at both limits and every interior knot when computing the along-axis envelope. Reject an interval outside the camera history, any missing fit, speeds below 8 m/s, recorded frame times beyond receipt or completion after receipt plus 50 ms. No extrapolation across gaps is permitted. A missing latest fit need not invalidate an older fully observed segment.

The independent timing case allows ±50 ms source time error plus ±20 ms exposure error. For an absent independent timestamp, the center is primary age plus 500 ms and half-width is 570 ms. The imposed 500 ms happens to equal the center of that reserve, so midpoint scores are favorable to missing timestamps in this experiment. In the primary and shared cases a timing assumption is intentionally violated.

| Timing and method | Used | Common | Along MAE (m) | Height MAE (m) | Speed MAE (m/s) | Displacement MAE (m) | False directions |
|---|---:|---:|---:|---:|---:|---:|---:|
| Independent, projection | 19,215 | 19,102 | 2.75 | 0.31 | 1.16 | 3.92 | 1 |
| Independent, path | 19,371 | 19,102 | 2.87 | 0.32 | 1.26 | 4.00 | 4 |
| Sparse, projection | 19,215 | 17,670 | 2.78 | 0.31 | 1.16 | 3.95 | 0 |
| Sparse, path | 17,859 | 17,670 | 2.90 | 0.32 | 1.26 | 4.01 | 2 |
| Primary, projection | 19,215 | 15,922 | 19.75 | 0.30 | 1.15 | 19.70 | 3,804 |
| Primary, path | 16,020 | 15,922 | 19.87 | 0.31 | 1.23 | 19.81 | 3,861 |
| Sparse shared, projection | 19,215 | 15,756 | 13.01 | 0.30 | 1.16 | 13.46 | 2,264 |
| Sparse shared, path | 15,856 | 15,756 | 13.14 | 0.31 | 1.24 | 13.54 | 2,305 |

All errors and false counts use the common set within each timing treatment. These are **single report** comparisons, before temporal confirmation. For independent timing the path had 3,046 gaps and 113 unavailable brackets. Projection lost 3,215 fits and had 100 cases without a recent exposure. The 737 crossing accounted for 169 path-only comparisons. Its mean absolute along-axis error remained above 7 m for both methods. On the raised approach, historical interpolation reduced speed error from 2.40 to 2.05 m/s but increased position error from 3.12 to 3.88 m.

Displacement uses the midpoint of the report-minus-optics interval. The optical errors compare the estimated state at the claimed time with the simulated aircraft at the actual position epoch. Speed is the component parallel to the runway and height is local vertical displacement. Repeating the wrong time on a second clock still leaves a large along-track error. The results favor testing the historical path as a fallback when a recent fit fails. Neither method proves a navigation fault.

## Reproduction

```powershell
python -B -m airwatch.epoch_path_study Results/rolling.sqlite Results/rotating.sqlite Results/paced.sqlite Results/epoch-path.sqlite
python -B -m airwatch.epoch_path_report Results/epoch-path.sqlite Results/epoch_path.csv
python -B -m unittest airwatch.test_epoch_path
```

Version 1 retains all 215,040 estimates including missing outcomes. Join local `results` to `packets` in the parent archive on recording ID, draw and packet index. The interval and position errors are metres, speed errors metres per second and times seconds. The recorded first and last ticks delimit the camera bracket. The `paired_` columns compare identical reports and `all_` columns cover all usable reports per method. The station metric removes the injected spatial error from the residual midpoint. Directional counts at 25 m exclude a direction already called on the unchanged report. A cross-check reproduced 228,060 nonmissing current-only decisions for the unshifted and ±25 m cases in the parent. The same five simulated passages and matched timing draws recur throughout.
