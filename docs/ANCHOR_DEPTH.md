# Correcting optical depth with paired box measurements

**Calibrating depth separately under each known sky reduced mean 3D error from 3.02 to 2.55 m on 1,600 matched moving-camera estimates.** False warnings dropped from 11 to four across 3,676 matched four-report windows. Correctly signed warnings increased in both directions. The improvement depends on the passage and timing conditions. Keep the current reference method for comparisons.

[All 1,320 summary rows](metrics/anchor_depth.csv) · [Models](../airwatch/anchor_depth.py) · [Replay](../airwatch/anchor_depth_study.py) · [Directional error analysis](ERROR_TERMS.md)

## Results with timing from separate aircraft

The following moving-view results use [Guarded detector measurements](ROTATING_ANCHOR.md) and [a common 500 ms timing mismatch](PIXEL_CLOCK.md). Each method has 3,676 available windows of 4,320. The position column averages Euclidean error over each method's own available 10 Hz estimates. Heights and ground speeds are compared to simulated trajectory truth separately in the CSV.

| Reference point | 3D states | Mean error | False at 0 m | Correct +25 m | Correct −25 m |
|---|---:|---:|---:|---:|---:|
| Original anchor | 1,601 | 3.47 m | 50 | 3,421 | 2,889 |
| Previous 4 m cap | 1,601 | 3.04 m | 11 | 3,138 | 3,214 |
| Blend with box center x | 1,601 | 2.92 m | 15 | 3,118 | 3,210 |
| Pooled ridge regression | 1,600 | 2.89 m | 5 | 2,999 | 3,324 |
| Pooled robust regression | 1,601 | 2.92 m | 9 | 3,065 | 3,274 |
| Mean by sky | 1,601 | 2.72 m | 5 | 3,166 | 3,245 |
| Robust regression by sky | 1,600 | 2.55 m | 4 | 3,172 | 3,251 |

### Where it helps and where it fails

* On the previously diagnosed B739 sunset crossing, the robust sky model reduced position error from 10.96 to 8.14 m and increased correct backward detections from 76 to 121 of 284. Mean absolute height error grew from 0.49 to 0.85 m. This passage motivated the analysis and cannot serve as independent validation.
* Across the moving A320neo observations, paired 3D error increased from 5.02 to 6.42 m on 134 states. The original detector and association still fail to support radio comparisons in the two difficult skies. See [the recovery study](WITNESS_GATE.md).
* The moving DA42 and DA62 improved from 1.35 to 0.89 m and 1.72 to 1.33 m. Both lost a few backward detections. Ground-speed errors increased slightly on these two passages.
* On the broader fixed Guarded cohort the robust sky model lowered mean error from 2.97 to 2.61 m. The number of position errors of at least 20 m rose from 22 to 28. All 28 came from the A320neo. False radio warnings fell from 20 to 10.
* With 100 ms additional unreported age on the moving target, the robust sky model increased correct forward calls from 2,013 to 2,107. False warnings also rose from nine to 15. Improving the position estimate does not remove the clock ambiguity.

## Models and data separation

Keep the [original stereo correspondences](CUE_DIRECTION.md), acquisition timing, [inclusive two-second fit](GRID_FIT.md) and simulated report draws unchanged. Fit calibration models only on the fixed-camera records of the four other aircraft seeds. The excluded seed covers every passage, sky and camera variant of the evaluation aircraft. Give each training seed equal weight, then equal weight to each underlying passage, each take of that passage and each observation within that take.

Use the average of the two unit viewing directions, normalized to unit length, as the depth axis. Approximate local sensitivity by the mean apparent physical width divided by the sine of the stereo angle. The training response is the true-minus-measured displacement along the depth axis divided by this sensitivity. The nine predictors consist of the log width ratio, two relative center offsets and an aspect ratio per box, log mean apparent width and stereo angle sine. They contain no target labels, aircraft colors, navigation reports or absolute trajectory coordinates.

Compare the weighted mean and median, standardized ridge regression with penalty 0.1 and eight robust reweighting steps using a Huber cutoff of 0.015 on the normalized response. Convert predictions back to meters and limit each adjustment to 12 m along the optical axis. The sky-specific mean and robust regressions additionally use the **known simulator sky preset** to choose a training subset. That information may be unavailable or misleading in the field. The regularization, cap and comparison choices are exploratory.

## Repeat and audit

```powershell
python -B -m airwatch.anchor_depth_study Results/pixel-clock.sqlite Results/grid-fit.sqlite Results/frozen-pairs.sqlite Results/rotating-anchor.sqlite Results/cue-direction.sqlite Results/vectors.sqlite Results/anchor-depth.sqlite Results/anchor_depth.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_anchor_depth
```

The local v1 archive preserves 30 calibration records including contributor take numbers and fitted coefficients. The 770 image trials cover 70 Guarded recordings and 11 methods. Join by take id to the grid archive. Decode state as (131,6) float64 position and velocity in east, north and up order, reason as 131 uint8 statuses. For each method and scenario, reuse the parent packet arrays with the shared clock, as implemented in `reports` and `score`. Matched columns compare with the 4 m cap. Observation sets can differ inside the same four-report window. Optical rows repeat across timing scenarios.

A separate audit checked all calibration memberships, reconciled 67,626 supported estimates and compared the capped controls to the original grid. The five moving passages also occur among the nine underlying fixed passages. Sky changes, model comparisons, repeated simulated radio draws and individual frames do not create independent flights. No production setting changed.
