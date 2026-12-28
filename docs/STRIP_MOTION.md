# Aircraft motion from the MicaPlex camera and a mapped runway

**The method works when the aircraft follows a known centerline.** Across ten saved A320neo and DA62 views, mean absolute errors were **1.96 m along the runway, 0.66 m/s in speed and 0.19 m in local height**. Moving the aircraft just 3 m sideways in the replay raised station error to 20.96 m. The single camera cannot tell whether the aircraft stayed on that line. This is a conditional offline result. It provides no new altitude measurement for the real Portland video.

## What the camera estimates

The simulated MicaPlex eye is between the two parallel 07 strips. We intersect calibrated bearings with each vertical plane through a mapped centerline. We require a unique solution in front of the eye on at least 90% of the prefix observations, with at least three seconds worth of samples in the first six seconds. Both lines are extended beyond the thresholds for approach and departure. A forward solution alone cannot distinguish runway traffic from a nearby taxiway, lateral offset or turn. See [earlier conservative runway bounds](RUNWAY_BOUNDS.md).

For each ray, the distance to the plane equals the eye's signed lateral distance from the line divided by the ray component toward the line. The method withholds projections when the magnitude of that component is below 0.08. For each of 131 estimates from 1.5 through 14.5 seconds, we fit local quadratic curves to station and up using a 2.5 s window and one robust reweighting. The derivative of the station curve gives signed speed. At least 55% nominal support, adequate coverage on both sides and a nearby exposure are required. These are overlapping samples with **1.25 s of lookahead** in addition to the initial runway selection. The extra closure check requires the full window.

The estimator receives only exposure times, camera rays, eye location and runway geometry. The local up coordinate refers to the simulator aircraft origin, not a barometric altitude, tire clearance or absolute elevation. A fixed view and the mapped plane provide depth. A panning camera against a blank sky lacks both constraints. The ground-truth trajectory and identities are used to generate perturbations and score predictions. The track with the most observations in the first seven seconds is frozen before scoring.

### Camera errors on evaluation views

Each number averages ten per-view mean absolute errors, pooling paired signs when applicable. Every centered view produced 131 estimates. Seven overlapping estimates in one heavy-weather DA62 departure included an observation with a mismatched identity. They remain in the errors.

| Controlled condition | Station, m | Speed, m/s | Local up, m |
|---|---:|---:|---:|
| Original centerline | 1.96 | 0.66 | 0.19 |
| Constant ±3 m lateral offset | 20.96 | 0.82 | 0.27 |
| Move sideways 5 m over 3 s | 16.64 | 3.05 | 0.28 |
| Move sideways 5 m over 14 s | 8.37 | 2.49 | 0.20 |
| Pointing change of about 0.08° on each axis | 8.87 | 1.87 | 1.20 |

The replay uses existing optical measurements. For lateral motion the experiment adds the difference between perturbed and original true bearings to the measured ray and normalizes again. It moves the reported trajectory too. The control has **no imposed report displacement**. Background, occlusion and aircraft appearance have not been rendered again. The pointing stress rotates only the observation. These stress cases isolate geometry and cannot establish real weather performance.

## Compare to a 1 Hz stream

Fourteen development views and ten evaluation views use separate random draws. Every view has 256 paired clock and report histories. The same histories are reused for all methods and perturbations on that view. Repetition measures timing sensitivity, not additional flights. These recordings have been studied before. We used development results to select the closure threshold before evaluating these draws.

Reports have ±8 ms jitter, 15% independent loss, 3 m correlated noise per coordinate, 0.45 m/s velocity noise per coordinate and a constant camera offset uniformly drawn from ±0.5 s. Match to the nearest 0.1 s estimate. The study uses five early reports at seconds 2–6 and five late reports at seconds 10–14, excluding the transition. Fit the early clock as the median station residual divided by optical speed, clipped to ±0.5 s. Subtract this time multiplied by the corresponding optical speed from each late residual. Use the median of at least three eligible late reports and require at least three early reports for clock fitting. The signed convention is report minus image. This test assumes a clean prefix and a known comparison window. It cannot recover a constant displacement hidden in the prefix.

Each history has a control and two ±40 m steps along the runway. A response requires an estimated magnitude of at least 20 m. A successful shift needs the correct sign, no mismatched identity in the audited supporting spans and absolute error at most 10 m. Missing responses count as failures. False responses use all scheduled controls as denominator. Coverage is given separately. The last column is conditional on a numerical estimate in the shifted cases, including identity errors. A dash means no estimates.

| Condition and method | Control coverage | False controls | Successful shifts | Shift MAE |
|---|---:|---:|---:|---:|
| Centered, single bearing tangent | 96.5% | 31.6% | 35.9% | 16.85 m |
| Centered, plane without clock fit | 96.5% | 17.9% | 38.7% | 12.7 m |
| Centered, plane with early clock | 93.9% | 0.0% | **87.5%** | 3.14 m |
| Centered, stricter angle | 56.7% | 0.0% | 50.7% | 3.16 m |
| Two 0.5 s gaps, early clock | 79.8% | 0.0% | 74.1% | 3.1 m |
| Two 0.5 s gaps, stricter support | 19.1% | 0.0% | 17.4% | 3.3 m |
| Two 1.1 s gaps, early clock | 0.0% | 0.0% | 0.0% | — |
| Constant lateral offset, early clock | 93.9% | 3.3% | 58.7% | 8.0 m |
| Fast lateral motion, early clock | 93.9% | 85.6% | 0.1% | 31.1 m |
| Fast lateral motion, closure | 0.0% | 0.0% | 0.0% | — |
| Slow lateral motion, early clock | 93.9% | 41.2% | 7.8% | 19.4 m |
| New hidden age, early clock | 93.9% | 49.9% | 12.0% | 23.6 m |

**The centered case had 2,403 numerical results in 2,560 controls and no false responses.** Of 5,120 shifted trials, 4,480 satisfied the full success rule. This ratio depends on the simulated trajectories exactly following the line. It is not a field accuracy estimate.

### Where the checks break

- A stricter angle requires a lateral ray component of 0.14. It excludes much of the jet traffic. Stricter support requires 85% of expected frames. Neither improved the total success rate in the centered replay. The two gaps are centered on 4.25 and 11.75 s. A zero false count with no coverage is uninformative.
- The closure check compares five-second camera displacements with trapezoidal integration of endpoint optical speeds. Withhold the entire comparison if fewer than 60% of endpoint pairs are valid or the 85th percentile absolute mismatch exceeds 15 m. It rejects all fast lateral-motion cases including real imposed shifts. Slow lateral motion still gives 2,111 false responses in 5,120 controls. A smooth wrong path passes this check. For pointing drift, false responses fell from 1,472 to 3 in 5,120 controls, with coverage falling from 93.9% to 56.7%. Closure audits identity on the whole valid track, which can also cost verified hits.
- New hidden age delays the late state by 0.15–0.80 s while preserving its timestamp. This causes 1,277 false responses in 2,560 controls. In a separate guard, increasing the negative threshold by 0.8 s times average available late reported speed suppressed all those false responses. It also dropped correctly signed, identity-verified **fresh backward** detections from 2,269 to 11 of 2,560. The guard does not improve the distance estimate. A camera alone cannot resolve that ambiguity.
- The tangent comparator uses a single interpolated ray and the measured velocity direction. It does not use runway occupancy. It withholds queries across camera gaps above 250 ms or more than 100 ms from a frame. Its untouched-clock comparison here uses different phases, timing draws and denominators from [the earlier clock study](FLIGHT_RESEARCH.md).

**Decision** Keep this method separate from tower alerts. An independent lateral observation and a reliable measurement timestamp matter more than stricter quality filtering. A useful next test is a genuinely separate viewpoint with its own calibration and clock errors. Multiple lenses on the same mast offer very little depth separation.

The [two-view follow-up](PAIR_MOTION.md) compares perpendicular and parallel separations with an independent simulated second camera. It also tests the effect of switching targets in one view.

## Reproduce

[Evaluation optics](metrics/strip_motion/evaluation_camera.csv) · [Evaluation comparisons](metrics/strip_motion/evaluation_comparison.csv) · [Development optics](metrics/strip_motion/development_camera.csv) · [Development comparisons](metrics/strip_motion/development_comparison.csv)

The first command checks all expected cells, paired counts and partitions and recomputes the main fractions with the Python standard library. The final two commands require the original, hashed Cadence836 optical cache and research dependencies. The CSV field `frames` counts query times. `verified` counts signed, identity-supported threshold crossings. `verified_10m` adds the distance tolerance. Compute pooled MAE from summed absolute error divided by summed scored trials. Do not count the same control multiple times across methods.

```
python -B airwatch/check_strip_motion.py
python -B -m unittest airwatch.test_strip_motion
python -B -m airwatch.strip_trials Results/Recognition/weather/Cadence836 Results/strip development
python -B -m airwatch.strip_trials Results/Recognition/weather/Cadence836 Results/strip evaluation
```
