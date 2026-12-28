# Two-camera motion replay

**A second viewpoint helped with lateral motion. Hidden report age remained a major source of false alarms.** On the same simulated 5 m sideways movement over 14 s, a [single camera with a centerline assumption](STRIP_MOTION.md) recovered 7.8% of ±40 m along-runway shifts. A simulated second camera 250 m across the runway direction raised recovery to 86.6%. When the report timestamp concealed extra delay, both methods recovered about 12%.

The first camera uses stored optical measurements from KDAB. **The second camera is a mathematical projection** with simulated calibration and timing errors. Its image detector, occlusions, lens distortion and weather are untested. No second site is installed or surveyed. The study does not establish any position accuracy for the real Portland recording.

## How far apart?

The table uses nominal second-camera errors and centered flight. Separation is measured from the simulated MicaPlex eye, either perpendicular or parallel to the 07L direction. The calculation tests geometry, not site accessibility. Coverage and false responses use all 2,560 control histories per row. Recovery uses all 5,120 shifted histories. A hit requires a signed response at the 20 m threshold, correct supporting identities and absolute displacement error no greater than 10 m. A missing answer counts against recovery.

| Separation | Control coverage | False controls | Recovery | Optical station MAE | Optical speed MAE | Optical up MAE |
|---|---:|---:|---:|---:|---:|---:|
| 1 m across | 0% | 0% | 0% | — | — | — |
| 30 m across | 56.7% | 6.1% | 25.1% | 13.74 m | 4.07 m/s | 0.32 m |
| 100 m across | 93.9% | 0.9% | 76.2% | 7.76 m | 2.27 m/s | 0.21 m |
| 250 m across | 93.9% | 0.0% | 86.6% | 3.14 m | 0.92 m/s | 0.19 m |
| 500 m across | 93.9% | 0.0% | 87.7% | 1.64 m | 0.47 m/s | 0.19 m |
| 250 m along | 56.7% | 3.3% | 30.0% | 11.50 m | 3.47 m/s | 0.28 m |

The one-metre geometry failed the minimum triangulation angle in every case. The 30 m row has a different mix of available aircraft than the 250 m row. Mean absolute errors (MAE) use only the optical query times that yielded an estimate. Height is the local up coordinate of the simulated aircraft origin. It is neither pressure altitude nor ground clearance. At 250 m across, lateral MAE was 0.40 m. Station MAE was 5.47 m for the four A320neo views and 1.58 m for the six DA62 views. These types use different runways, ranges and weather sets. This is not evidence that one aircraft type is easier to measure.

These results complement the [two-bearing bounds](PAIRED_BEARINGS.md). Those bounds ask what discrepancy is guaranteed under stated tolerances. Here we measure point estimates and failures at a smaller imposed displacement under sampled errors. The metrics are different. Shared lenses still provide coverage, but a separate location provides a much larger crossing angle.

## What changes the conclusion?

At 250 m across, the nominal model scored 2,403 of 2,560 controls. An identity audit flagged 134 scored histories that used a mismatched supporting observation. Their estimates remain in the error and false-response counts. The comparison credited 4,432 of 5,120 shifts.

| Case at 250 m across | Control false responses | Shift recovery |
|---|---:|---:|
| Centered, nominal | 0 / 2,560 | 4,432 / 5,120 |
| Move sideways by 5 m over 14 s | 0 / 5,120 | 8,868 / 10,240 |
| Move sideways by 5 m over 3 s | 0 / 5,120 | 8,862 / 10,240 |
| Camera B timing offset up to 250 ms | 40 / 2,560 | 4,214 / 5,120 |
| Camera B pointing drift up to 0.08° per axis | 303 / 2,560 | 3,060 / 5,120 |
| Camera B switches to a point 40 m behind | 951 / 2,560 | 0 / 5,120 |
| Hidden position age of 0.15–0.80 s | 1,276 / 2,560 | 616 / 5,120 |

The same aircraft trajectory moves in both cameras and in the unshifted report. Lateral cases pool both signs. We adjust the first ray by the true change of direction while retaining its prior angular error. The second bearing is generated independently from the moved position. This does not recreate changes in appearance or visibility.

The extra camera estimates a position at exposure time. It cannot determine when a stale report was measured. For a constant velocity, time and along-track displacement remain interchangeable. The system cannot diagnose spoofing or jamming from these discrepancies.

## Can a camera switch pass the checks?

We used a second set of timing draws. Camera B switches to a point ±40 m along the aircraft path, either abruptly or by blending to it over three seconds. The switch represents a failure of target association. It does not model a real second airplane. A continuity check extrapolates ten 10 Hz triangulated positions from each side of every possible boundary to the midpoint. It withholds the clip if fewer than 80% of boundaries have data or the largest jump exceeds the larger of 10 m and six scaled median absolute deviations. A follow-up also applies the [five-second motion check](STRIP_MOTION.md) with a 15 m cutoff. We added this combined rule after observing the gradual failure, so it needs new confirmation.

| Case, 250 m across | No veto | Jump veto | Both vetoes |
|---|---:|---:|---:|
| Abrupt switch, false controls / scored | 1,969 / 4,894 | 1 / 2,926 | 1 / 2,926 |
| Gradual switch, false controls / scored | 1,969 / 4,894 | 1,969 / 4,894 | 1 / 2,926 |
| Pointing drift, false controls / scored | 324 / 2,447 | 324 / 2,447 | 11 / 1,829 |
| Correct pairing on centered flight, successful shifts / scheduled | 4,476 / 5,120 | 4,476 / 5,120 | 4,290 / 5,120 |

The smaller false count does **not** mean the remaining pairs were correct. All 2,926 accepted switch histories still contained a wrong match. At this location B looks nearly along one runway. Moving the simulated point along that line barely changes its bearing. On the opposite side the affected runway changes. A smooth trajectory is weak evidence of common identity. Both rules are offline vetoes, not live association logic.

## Measurement protocol

- Use 14 development and 10 evaluation recordings from the earlier [camera study](STRIP_MOTION.md). Regenerate the same 256 paired 1 Hz report histories per view for comparison. The second-camera audit uses a separate seed. The synthetic views have been examined in earlier studies. Repeated histories do not count as independent flights.
- Camera A keeps a single early optical track. Interpolate unit rays at 10 Hz only across gaps up to 250 ms. Camera B uses 16 independent error histories per view in each noisy scenario, each reused for 16 report histories. The nominal model adds uniform ±20 ms clock error, ±5 ms jitter, per-axis uniform ±0.02° fixed pointing error and 0.01° Gaussian frame noise. The timing stress changes the clock bound to ±250 ms. The drift stress replaces the constant pointing bias with a ramp between 6.5 and 9.5 s. Camera positions are exact. The ideal B condition adds no perturbations. No reported position or runway membership enters triangulation.
- Find the closest forward points on the two rays. Reject crossing angles within 1° of parallel or antiparallel. Reject ray gaps larger than the greater of 3 m and 0.2% of the shorter depth. Fit quadratic motion to the midpoint over 25 samples with at least 80% support, an observed center and at least six samples on either side. This gives **1.2 s lookahead** and 131 overlapping estimates per camera realization. The motion is projected onto one fixed 07L direction for comparison. The previous one-camera method uses the assigned strip direction, which differs slightly on 07R.
- Freeze the optical fit before comparing to 1 Hz reports. Use five early and five late opportunities with independent 15% packet loss, correlated 3 m position noise, a constant ±0.5 s camera-to-report offset and ±8 ms report jitter. Require at least three matches per window. Use the [early clock rule](STRIP_MOTION.md), then add the constant ±40 m step to the late residuals. Translation commutes with the median, so the control absolute error equals the absolute estimation error for each sign. Positive means report ahead of optical estimate. No real timestamp is recovered here.
- Geometry and identity are separate. Labels audit only the supporting spans of the estimated positions used for comparison. Rejection thresholds and motion estimates see no target identities. The camera switch is a deliberate stress case, never a suggested real-world frequency.

## Reproduction

[Evaluation metrics](metrics/pair_motion/evaluation.csv) · [Development metrics](metrics/pair_motion/development.csv) · [Evaluation vetoes](metrics/pair_motion/guard_evaluation.csv) · [Development vetoes](metrics/pair_motion/guard_development.csv)

Run the first command with the standard library for a table and consistency audit. The optional chart requires Matplotlib. Rebuilding the trials requires the pre-existing hashed Cadence836 camera cache and project dependencies. Repeat the final two commands with `development` and different output filenames for the other partition.

```
python -B airwatch/check_pair_motion.py
python -B -m unittest airwatch.test_pair_motion
python -B -m airwatch.pair_chart Results/camera_geometry.png
python -B -m airwatch.pair_trials Results/Recognition/weather/Cadence836 Results/pair.csv evaluation
python -B -m airwatch.pair_guard Results/Recognition/weather/Cadence836 Results/guard.csv evaluation
```

The CSVs store counts and summed errors. Divide summed optical errors by solved queries and summed displacement error by scored controls. Divide successful shifts by twice the scheduled controls. Avoid pooling the same histories across layouts. The next field test needs time synchronization, surveyed camera poses, shared visibility and independently verified pairing. No placement or equipment purchase follows from these illustrative separations alone.
