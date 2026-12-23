# Can two optical stations resolve the missing depth?

A report shifting by 150 m exactly along the sightline produced [no raw angular responses in the analytical test](DIRECTIONAL_SENSITIVITY.md). Multiple lenses sharing an optical center still lack parallax. Two cameras observing the **same aircraft** from sufficiently separated locations give another geometric constraint. This is a field-planning calculation. No second camera is installed, no paired imagery has been captured at KDAB and no rooftop separation is assumed available.

## Measurement model

Each station supplies an estimated eye position x, a unit bearing u, an angular allowance α and an additional spatial allowance e. Model the common target point as

```text
p = x + t u + q + z
t ≥ 0       q perpendicular to u       |q| ≤ t tan α       |z| ≤ e
```

Allow for camera-position uncertainty, differences in the point being tracked on the aircraft and motion since exposure. For the last term multiply an independently chosen speed limit by the absolute time difference **plus** the possible timestamp error. A camera measurement at a wingtip and a report tied to an antenna need a nonzero reference-point allowance. A biased attitude calibration needs an adequate angular allowance. Inconsistent altitude datums also invalidate the comparison.

For the second station with eye y, ray v, half angle β and allowance f, let c = u·v and s = |u × v|. Its nonnegative forward depth cannot exceed

```text
M(t) = (x − y)·v + e + f + (c + s tan α)t.
```

For a unit n perpendicular to v, a necessary condition on t is

```text
|n·(x − y + t u)| ≤ e + f + |n × u| t tan α + M(t) tan β.
```

Intersect these linear inequalities along two perpendicular directions and their diagonals with M(t) ≥ 0 and t ≥ 0. Exchange the cameras for the other depth interval. Project both truncated cones onto each world axis and the primary bearing and intersect the corresponding scalar intervals. The results are conservative outer bounds. A nonempty intersection does not guarantee consistent bearings. A component can remain unbounded. These limits have no statistical coverage guarantee if any assumed input tolerance is exceeded.

## Geometry example

Consider an aircraft due north of camera A at the same height and camera B displaced east. Use the true directions as the measured values. Give each camera a 0.02° error allowance and 0.1 m of spatial uncertainty. Give the report 9 m of uncertainty and shift it 150 m farther north. These are idealized design inputs. The table gives the possible **reported minus optical** displacement along A's ray. Negative and positive limits together leave the sign unresolved.

| Range | Separation | Synchronized | B uncertain by 20 ms at up to 70 m/s |
|---:|---:|---:|---:|
| 1 km | 10 m | +44 to +243 m | −106 to +374 m |
| 2 km | 10 m | −230 to +439 m | −556 to +685 m |
| 2 km | 25 m | +6 to +280 m | −113 to +386 m |
| 2 km | 50 m | +75 to +221 m | +18 to +276 m |
| 2 km | 100 m | +109 to +191 m | +80 to +218 m |
| 3 km | 50 m | −3 to +291 m | −91 to +372 m |
| 3 km | 100 m | +71 to +227 m | +28 to +268 m |

At 2 km a 25 m separation barely resolves this sign under ideal synchronization. Adding only 1.4 m of possible motion at the second camera makes the sign unresolved. Separation parallel to the sightline gives substantially less parallax. With 0.5 m of lateral separation the example has no finite far limit at any of the three ranges.

## Local JSONL consumer

Each line gives one previously associated optical pair. The example uses common local east, north and up metres and seconds on the same clock. The report is optional. The speed limit and error allowances must come from outside the disputed report. A stale pair has no estimate. An inconsistent result means the two optical observations violate the assumed geometry before considering the report. A zero sign means unresolved. A nonzero sign gives a conditional discrepancy, without identifying its cause.

```powershell
'{"track":"one","t":20,"observations":[{"camera":"A","t":20,"clock_s":0,"eye_enu":[0,0,0],"ray_enu":[0,1,0],"angle_deg":0.02,"radius_m":0.1},{"camera":"B","t":20,"clock_s":0,"eye_enu":[25,0,0],"ray_enu":[-0.01249902355,0.999921884,0],"angle_deg":0.02,"radius_m":0.1}],"report":{"position_enu":[0,2150,0],"radius_m":9}}' | python -m airwatch.paired_stream --speed-limit-mps 70 --max-age-s 0.05
python -m unittest airwatch.test_paired_bearings airwatch.test_paired_stream
```

The program accepts `--events path.jsonl` as an alternative to stdin. It does not perform identity association, estimate clock alignment or choose its assumptions from the reported position. The spatial estimates are independent of the optional report. The reported coordinates enter only at the final subtraction.
