# How much displacement error survives exact bearings and time?

**On 3,445 complete unshifted replays, the median error of the fitted horizontal displacement was 72.65 m with measured bearings and 71.59 m with exact bearings at the simulated measurement times.** In the latter calculation the median absolute error was 71.58 m parallel to the mean viewing direction and 1.09 m perpendicular to it. This difference concerns a particular set of approach geometries and simulated report errors.

[Plan](PROJECTION_VECTOR_LIMITS_PLAN.md) · [Results](metrics/projection_vector_limits.csv) · [Calculation](../airwatch/projection_vector_limits.py) · [Replay](../airwatch/projection_vector_limits_study.py) · [Tests](../airwatch/test_projection_vector_limits.py)

## How the comparison was made

We kept the [three original four-receipt windows](PROJECTION_ENCOUNTER.md) and required at least two valid pairs in each. We fitted one [constant east and north displacement](PROJECTION_VECTOR.md) to all participating reports. The camera track, report membership and exposure schedule were fixed before any substitution. Each change of bearing alters both the design matrix and the distances fitted to it.

The measured calculation used the selected optical points. For the first substitution we used the aircraft origin from the 10 Hz simulation trajectory interpolated at the selected exposures. For the second we used the true simulated position at each report's measurement time. These substitutions retained the noisy position reports. As a numerical check we also removed position errors from the last calculation. All reference positions were available only to the evaluator.

For each complete replay, the scoring axis is the normalized sum of the horizontal unit bearings to the simulated origins at measurement time. Parallel and perpendicular errors are the absolute components of the fitted vector along and across that axis. They need not equal along-track and cross-track errors. The experiment injected no displacement, so the vector error is its Euclidean length.

## Guarded with shared timing

Of 5,280 replays, 394 had partial evidence and 1,441 had none. All 3,445 complete histories retained two independent columns and a defined mean direction under every substitution. The table gives medians except where indicated. Distances are in meters.

| Bearing and report choice | Condition number | Vector error | 90th percentile error | Parallel | Perpendicular |
|---|---:|---:|---:|---:|---:|
| Measured image point | 78.21 | 72.65 | 195.12 | 72.65 | 1.13 |
| Exact point at exposure | 78.42 | 72.65 | 193.78 | 72.62 | 1.12 |
| Exact point at measurement | 78.22 | 71.59 | 190.90 | 71.58 | 1.09 |
| Exact point and error-free report at measurement | 78.22 | 0.00 | 0.00 | 0.00 | 0.00 |

In 3,416 of the 3,445 measured fits the parallel error exceeded the perpendicular error. The corresponding number with exact points at measurement time was 3,420. With the position error removed, every estimated component was smaller than one micrometer in absolute value. A comparison of the two residual components at numerical zero has no meaning and is left blank.

## Changes within the same replay

| Change | Error decreased | Error increased | Median change, m | 10th to 90th percentile, m |
|---|---:|---:|---:|---:|
| Measured to exact at exposure | 1,777 | 1,668 | −0.49 | −17.41 to +15.18 |
| Exact at exposure to exact at measurement | 1,716 | 1,729 | +0.04 | −10.25 to +10.35 |
| Measured to exact at measurement | 1,759 | 1,686 | −0.31 | −19.99 to +18.07 |

For the end-to-end substitution the median paired change was −0.31 m. The difference between the two separate medians was −1.06 m. The former summarizes changes within histories. The latter compares two distributions whose middle observations can come from different histories. Omitting one passage at a time gave median paired changes from −0.53 to −0.17 m. Omitting one aircraft seed gave −0.65 to −0.09 m.

With exact bearings at measurement time the only remaining offset in the signed distances comes from simulated position error. The nearly parallel rows of the design make the estimate particularly sensitive to that error along the viewing direction. An inaccurate optical point can occasionally offset a report error. The individual increases after substitution therefore matter even where the median changes little. These results establish neither a universal error floor nor a field accuracy claim.

## Reproduction

```powershell
python -B -m unittest airwatch.test_projection_vector_limits
python -B -m airwatch.projection_vector_limits_study Results/vector.sqlite Results/anchors.sqlite Results/report-projection.sqlite Results/pixel-clock.sqlite Results/limits.sqlite Results/projection_vector_limits.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

Replay requires four original private archives and new destinations. The study retains the original packet masks, scoring axes, fits, singular values and signed components with links to the bearings, trajectories, exposures and reports. The public file counts missing fits and rank loss by stage. Comparisons use common support across all four stages. Each paired change is the stage error minus the baseline error in meters. The measured-to-measured row provides the unchanged baseline.

Independent verification used the intersection of two pixel planes for the measured ray, trajectory interpolation at the exposure and measurement times, and a QR solution of each fit. It reconciled all 168,960 fit slots including missing outcomes, and all 1,400 fields in the 40 aggregate rows. The [original vector comparison](PROJECTION_VECTOR.md) provides the block-level estimates.
