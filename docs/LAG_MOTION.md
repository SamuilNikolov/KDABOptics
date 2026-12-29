# Estimating a common time offset from aircraft motion

**A turn can reveal a time error while preserving a fixed spatial discrepancy. A discrepancy that follows the turn can disappear into the timing estimate.** In a 500 ms timing test, fitting the time offset from changing position and velocity cut mean horizontal discrepancy error from 29.31 m to 7.52 m on 642 matched sequences. It recovered 440 forward 25 m shifts fixed in ground coordinates. Only nine were recovered on the correct side when both reported position and velocity followed a shifted path.

[All signed offsets, paths and fits](metrics/lag_motion.csv) · [Blind time estimate](../airwatch/lag_motion.py) · [Simulated reports](../airwatch/lag_simulation.py) · [Replay](../airwatch/lag_study.py)

## Equal scoring opportunities

These are **analytical KDAB stereo rays** from the [turn study](TURN_GEOMETRY.md), with known point associations, half-pixel Gaussian errors, a 24° 3840 × 2160 pair and a four-second quadratic motion fit. The following table uses a common 500 ms lag with ±50 ms packet jitter. A warning requires the mean horizontal discrepancy vector over the available reserved reports to be at least 20 m long. For a shifted case, count it on the correct side only if the estimated vector also points into the same half-plane as the planted vector. This diagnostic differs from the [1 Hz confirmation rule](FRESHNESS_CASES.md).

| Timing method | Offset MAE, no shift | False warnings at 0 m | Fixed +25 m | Following heading +25 m | Following heading, velocity changed too |
|---|---:|---:|---:|---:|---:|
| Assume synchronized | 500 ms | 568 | 0 | 0 | 0 |
| Centered positions | 126 ms | 24 | 429 | 11 | 11 |
| Velocity | 129 ms | 42 | 420 | 418 | 21 |
| Joint | 107 ms | 22 | 440 | 199 | 9 |
| Known common offset | 0 ms | 0 | 623 | 620 | 620 |

All counts use the same 642 sequences, including 22 false warnings with the joint method. For the last column that method issued 18 warnings, nine on the wrong side. Its estimated lag was biased by −505 ms. The known-offset reference still has random packet jitter, measurement noise and imperfect optical positions. Its 3.18 m mean vector error gives a useful comparison. The joint method recovered 500 fixed backward shifts but only eight backward shifts with matching velocity changes.

The underlying panel has five simulated aircraft, two turn segments per aircraft, six optical noise draws and 16 report schedules per segment. Each report schedule repeats across the six optical draws. Of 960 combinations, 300 lacked four calibration pairs and 18 lacked enough time span. Only seven of the ten turn segments contributed any scored results. Overlapping windows and resampled noise do not add independent flights.

## Failure checks

* On constant-velocity controls through the same midpoints, optical noise made 15 of 960 combinations pass the motion gate despite there being no true velocity variation. Constant translation and time shift are indistinguishable at constant velocity.
* With the second camera 20 ms behind the first, joint mean vector error at zero shift rose to 19.60 m and warnings to 216 of 642. Estimating a common offset cannot fix the relative timing of the cameras.
* With a two-second line fit on turns, joint estimation gave 627 false warnings in 660 scored sequences. The lag bias was −666 ms. A velocity estimated over a trailing line segment can describe earlier motion.
* With no injected common lag, the joint fit still warned on 23 of 642 synchronized-camera sequences. This method can add error. It is an offline experiment with no change to the live tower.

## How it works

1. Schedule 12 reports at 1 Hz with 15% loss. Sample the simulated trace at nominal time minus the common lag plus independent uniform jitter. Add Gaussian position noise (3 m per axis with lag-one correlation 0.9⁵) and independent velocity noise (1 m/s per axis). Use four common offsets from −500 to +1,000 ms. A negative offset is a clock difference.
2. Compare each of the first eight reports against the optical path over −1 to +1.5 s in 100 ms steps. Require valid optical estimates for every candidate lag within an included report. Require four such reports spanning at least four seconds and a horizontal optical velocity spread of 3 m/s. This calibration uses the full candidate window, including later optical frames.
3. For each lag, subtract the mean horizontal position residual before measuring the remaining mean squared error. This removes a fixed translation. Compare with the uncentered velocity residual and a joint loss that divides the two errors by 9 and 1 respectively. Choose the minimum without the injected lag or shift. Every fixed translation produced exactly the same lag choices as the zero-shift control.
4. Freeze the offset and use only the final four radio reports to score the mean discrepancy. At least one usable reserved report is required. Optical fit windows may overlap. Fixed displacements follow the turn midpoint direction. Along displacements rotate with instantaneous ground track. Tied displacements also change reported velocity by the time derivative of the offset. Absolute aircraft identification is assumed.

## Repeat and audit

```powershell
python -B -m airwatch.lag_study Results/turn.sqlite Results/lag-motion.sqlite Results/lag_motion.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_lag_motion airwatch.test_lag_simulation
```

The local v1 archive links each geometry to its parent ID. The noise table preserves seed, timing jitter, packet presence and two-dimensional errors. Straight controls keep synthetic points, status and estimates. Radio rows store observed state and inserted change as float64 (16,12,2,2) in position and velocity order, east then north. Lost reports retain their simulated values and must be masked. Trials add lens timing condition and fit. Use the [turn unpacker](../airwatch/turn_study.py) for the zlib arrays. The 96 rows per trial are ordered by optical draw, then radio draw. Used is uint8 (96,12), status uint8 (96), spread float32 m/s (96), choice int8 (96,3) with −1 unavailable, estimate float32 metres (96,5,2) and target float32 metres (96,2). Choices index the lag grid. Method order, status codes and settings are in metadata. The CSV scores only common usable trials, even for the references. Holdout availability counts the larger set with usable future data before the calibration gate. Blank error values denote empty comparisons.
