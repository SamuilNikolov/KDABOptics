# Measuring ground track through a turn

**A four-second quadratic fit reduced mean course error from 4.66° to 0.98° on the same 6,823 simulated turn checks.** Speed error rose from 0.29 to 0.66 m/s. Just 20 ms of camera mismatch raised mean 3D error to 14.62 m even as the course still looked accurate.

[All conditions and sensor formats](metrics/turns.csv) · [Motion fit](../airwatch/turn_fit.py) · [Study](../airwatch/turn_study.py) · [Earlier straight flight image checks](MOTION_VECTORS.md)

## Conditional accuracy and availability

These are analytical sightlines to the same known point on each simulated aircraft. The experiment assumes correct association and supplies no pixels, detector or ADS-B inputs to the motion fit. We can measure the effect of geometry and timing here. Field performance also depends on visibility, aircraft appearance and tracking.

The table uses the 24° horizontal 3840 × 2160 pair with 0.5 px Gaussian noise per axis and camera. Of 9,660 scheduled checks, 6,823 had a course for all five methods. The first two counts use each method's own coverage. Errors use the common checks. The constant 07L course had 91.13° MAE on that common set.

| Fit | Available | Within 5° | Track MAE (°) | 3D MAE (m) | Speed MAE (m/s) |
|---|---:|---:|---:|---:|---:|
| Line, 2 s | 7,013 | 3,586 | 4.66 | 1.62 | 0.29 |
| Line, 1 s | 7,095 | 6,135 | 3.00 | 1.26 | 0.79 |
| Quadratic, 2 s | 7,014 | 5,771 | 2.75 | 1.27 | 1.14 |
| Quadratic, 4 s | 6,834 | 6,784 | 0.98 | 0.94 | 0.66 |
| Penalized quadratic, 2 s | 7,013 | 5,930 | 2.58 | 1.22 | 1.03 |

Dividing the negative wrapped error by the local signed turn rate gives a lag equivalent in seconds. Its median fell from 1.00 s to 0.02 s between the two-second line and four-second quadratic on their available samples. This describes the filter's response to a turn. It does not measure processing time or camera delay. With ideal input the two-second quadratic was already within 0.01° on average. The longer window helps with noisy points.

## A good course can hide a poor position

Each row adds a single change to the same noisy stereo pair, using the four-second quadratic. Errors are conditional on availability in that row. The support changes slightly with timing and alignment. These are sensitivity tests.

| Condition | Available / 9,660 | 3D MAE (m) | Height MAE (m) | Course MAE (°) | Within 5° |
|---|---:|---:|---:|---:|---:|
| Synchronized | 6,834 | 0.95 | 0.05 | 0.98 | 6,784 |
| B image 20 ms older | 6,828 | 14.62 | 0.78 | 1.01 | 6,776 |
| B yaw 0.01° high | 6,833 | 9.11 | 0.39 | 0.98 | 6,782 |
| Random 10% pair loss | 6,155 | 1.00 | 0.06 | 1.03 | 6,101 |

Under synchronized noise, the four-second fit returned 3,097 courses at 24° HD, 2,898 at 60° HD, 2,942 at 60° UHD and 2,293 with the 150° square fisheye. Some lower-coverage configurations have smaller conditional errors. At 24° UHD, 1,932 checks failed the scatter test, 534 lacked a current observation, 276 had too few points and 84 spanned too little time. Avoid ranking cameras by survivor error alone.

## Reproduce and reuse

```powershell
python -B -m airwatch.turn_study Results/turn.sqlite Results/turns.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_turn_fit
```

Use the local KDAB circuits. Each of five simulated aircraft contributes two 16 s intervals centered between crosswind and downwind or base and final. The first camera uses the modeled roof location. The simulated second station is offset 250 m across the runway axis and 60 m up. Both aim at the midpoint of the turn for the entire interval, a favorable setup using the known route. HD is 1920 × 1080, UHD is 3840 × 2160 and the equidistant circular fisheye uses a 2160 × 2160 sensor.

Sample at 30 Hz with 4 s of extra history. Query every third slot including both endpoints. The midpoint of the closest points on two valid forward rays is the observation. Reject poor intersection geometry with the existing [stereo checks](../airwatch/pair_motion.py). Fit position and velocity at the current exposure, using integer-indexed samples including both ends. Require a current observation, at least 40% of the nominal span in samples with a minimum of 12, at least half the window in elapsed coverage, a 90th percentile fit residual at most 15 m, speed at most 110 m/s and absolute climb at most 12 m/s. The penalized fit adds 0.15 times the squared acceleration norm to the sum of squared residuals.

Score ground track clockwise from north at ground speeds of at least 8 m/s. Course is distinct from nose heading. The truth velocity uses a centered 100 ms difference for scoring only. Estimate turn rate over 0.5 s and omit lag below 1°/s absolute rate. The CSV gives mean absolute errors except for median signed lag and the 95th percentile absolute angle. `all_within5` counts absolute errors strictly under 5° and can be divided by `scheduled` to include outages. `paired_*` restricts comparisons to shared valid courses within a sensor and condition.

The private version 1 archive joins observations and trials by turn ID, sensor and condition. It stores configuration, code and circuit hashes, camera poses, seeds, reason codes and compressed arrays in row-major order. Decode points as (6,601,3), truth as (161,2,3), rate as (161,), state as (6,161,2,3), metrics as (6,161,7), observation reasons as (6,601) and fit status, counts and scatter as (6,161). Positions and velocities are east, north, up in m and m/s. The last metrics axis is listed in settings. Arrays use little-endian float32 except reasons, status and counts in uint8. Fits and scores run before compression. Noise uses seed 471063 plus turn ID and is shared across sensors, conditions and methods. Only the first identical ideal draw counts. Group by circuit for later analysis. The six noise realizations, repeated methods and overlapping windows are dependent.
