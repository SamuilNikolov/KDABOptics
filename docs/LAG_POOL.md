# Calibrate the receiver clock on other turns

**Estimating time from other aircraft recovered 503 of 642 rotating +25 m discrepancies. Fitting time on the aircraft under test recovered nine.** The reference turns and the test aircraft shared the same 500 ms time offset by design. This is a controlled geometry result. A shared clock is a strong assumption that needs to be tested separately from packet age.

[Results](metrics/lag_pool.csv) · [Transfer method](../airwatch/lag_pool.py) · [Replay](../airwatch/lag_pool_study.py) · [Single-track baseline](LAG_MOTION.md)

## What changed

A discrepancy that follows the aircraft through a turn can look like a timing difference. Calibrating on the other aircraft prevents the target discrepancy from changing its own clock correction. The table compares joint position and velocity timing on the same 642 sequences with valid calibration and held-out reports. It uses the four-second quadratic fit on analytical stereo rays. Position noise, timing jitter, packet loss and the optical errors are identical across the comparison.

| Metric | Fit on target | Median from other aircraft | Mean from other aircraft |
|---|---:|---:|---:|
| Mean horizontal vector error without a shift | 7.52 m | 4.79 m | 4.58 m |
| False warnings without a shift | 22 | 0 | 0 |
| Correct-side warnings for rotating +25 m with corresponding velocity change | 9 | 503 | 520 |
| Correct-side warnings for rotating −25 m with corresponding velocity change | 8 | 568 | 575 |

Of 960 scheduled combinations, 768 had sufficient target reports and optical data in the scoring interval. The external calibration recovered 126 that lacked usable target calibration. Across all 768, median timing error averaged 53.81 ms in absolute value. There were 617 correct forward and 679 correct backward rotating cases. The remaining 192 scheduled sequences had no usable target comparison. On straight controls, external timing also permitted 768 comparisons, versus 15 by fitting on the target. Mean vector error on these 768 was 4.67 m.

## Challenge the shared-clock assumption

Count all 768 usable turn cases for each condition. The additional timing errors below are applied **after** estimating the common offset. They represent a calibration transferred to a clock that differs by the stated amount. They do not reproduce independently jittering upstream ADS-B histories.

| Median calibration | False warnings at zero | Correct rotating +25 m | Correct rotating −25 m |
|---|---:|---:|---:|
| Common offset | 0 | 617 | 679 |
| Correction 100 ms too short | 9 | 322 | 762 |
| Correction 100 ms too long | 10 | 760 | 447 |

* A 20 ms mismatch between the two optical cameras produced **194 false warnings** even with the shared common offset. The transfer cannot calibrate the individual cameras.
* Substituting a rotating +25 m displacement with corresponding velocity changes in one donor aircraft produced two to seven false warnings, depending on the donor. When every donor had that error, the median produced 495 false warnings and no correctly signed forward detections.
* The experiment has ten segments from five simulated aircraft. Each segment reuses six optical noise draws and 16 simulated feed schedules. These are repeated simulations. There is no field estimate of false alarm probability, attribution to GPS interference or validation on real flight data.

## Method and reproduction

Exclude both turn segments of the target aircraft, including any straight controls generated from those turns. For each other aircraft take its available offset choices from the first eight 1 Hz calibration reports in each turn. Average the two choices when both exist. Require at least three of the four donor aircraft. Compute a median or mean over aircraft, using the same detector condition and motion fit. Apply this offset to the target's last four report opportunities using linear interpolation of the optical positions. No target reports or target optical estimates enter the calibration. Each simulation index uses separate seeds across geometries. The study assumes the donor turns are available before the target and does not model elapsed clock drift between passages.

A warning requires a horizontal mean discrepancy vector at least 20 m long. A correct-side warning additionally requires the estimated vector to point into the same half-plane as the planted displacement. No warning is inferred from a missed comparison. The single-track method can select different times under each injected shift. For external calibration the clean donor times remain fixed when the target changes.

```powershell
python -B -m airwatch.lag_pool_study Results/lag-motion.sqlite Results/turn.sqlite Results/lag-pool.sqlite Results/lag_pool.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_lag_pool
```

The v1 archive keeps 660 calibration records and 6,930 estimates. Use the [parent array layout](LAG_MOTION.md#repeat-and-audit). Each calibration stores four groups of local donor IDs, float32 group choices (4,96), float64 combined offsets (96) in 100 ms ticks and uint8 status (96). Trial estimates use float32 horizontal metres (96,2) and uint8 status. Join to the parent by target ID, path, condition and shift at the curve4 fit and five lag ticks. The four single-donor conditions index the sorted donor groups after excluding the target. In the CSV, all refers to externally supported outcomes. Paired and self refer to shared support only. Hit and reverse separate correctly signed and opposing warnings. No real-time logic changed.
