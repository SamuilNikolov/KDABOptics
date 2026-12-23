# Height and depth from apparent wingspan

[Elevation857](ELEVATION.md) found 108 false height signs in 212 verified windows when 500 m of horizontal error violated the assumed 50 m limit. Here a second measurement path estimates height without using the reported ground coordinates as a scale. The link to the aircraft still depends on report history. This is a cross-check, with no automatic choice of which estimate to trust.

## Local comparison

```powershell
$r = "Results/Recognition/weather"
python -m airwatch.span_component_stream --events "$r/AxisExample852/events.jsonl" --id S04
```

Use a stationary, calibrated camera, synchronized 5 Hz positions with ellipsoid heights and an established single-target link. Feed the same arrival events as [elevation replay](ELEVATION.md). The local east, north, up origin and optical reference point must agree. Do not compare barometric height directly with this output.

- `bearing_height` reproduces the earlier six-second estimate. `span` uses only observations with an unassisted frontal-span distance. No runway-based scale is accepted. A ready bearing history may still lack a usable optical distance.
- `up` measures **report minus optical** height in the local up direction. `depth` measures the horizontal component along the camera azimuth, positive away from the eye. Its axis rotates as the aircraft moves. Neither quantity estimates total horizontal error.
- The two-second optical fits require a second of future observations. At least 25 span samples must cover five seconds with no separation above 650 ms. The output lists actual report timestamps. The reported mean is for those samples, without extrapolation to the decision time.
- Intervals vary a hypothetical fractional error from 0 to 20% of measured distance. Zero sign means unresolved. The fraction where zero first enters the interval is a sensitivity result, **not** a measured range accuracy. Wrong aircraft size, foreshortening and non-frontal views may invalidate even the largest allowance.

## Model

Each sample uses measured unit bearing **r** at packet time, range **d** at the first following camera exposure and an eye-relative report **p**. Subtract **d r** from **p**, then project onto either the vertical axis or the horizontal azimuth unit vector **a**. Average the resulting scalar observations with equal weights.

The scale allowance permits a different error at every exposure. Let **f** denote the error fraction, **L** the time from report to exposure and **c** the unit-sphere chord for 0.05°. Under those angular and distance limits, and a 100 m/s maximum rate of range change, each projected optical error is bounded by

```text
d c + (f d + 100 L) min(1, |a · r| + c)
```

This splits the vector error at the measured range times the true bearing. The first term covers bearing error. The second covers range error and the short exposure lag. We average the bounds, allowing common biases to persist. Then add a 250 ms clock allowance at 6 m/s vertical or 100 m/s horizontal speed, and three modeled standard deviations for the mean of correlated 3 m position noise (0.9 per 200 ms). The limits are development assumptions, not estimated confidence levels. The aircraft may exceed them. Position noise can also affect which samples are linked.

## First replay

The CLI matched all 80 in-memory outputs on the synthetic A320neo squall example, with 39 ready estimates. Ten overlapping windows were fully within a +25 m north, +10 m up report shift. Their apparent-span height estimates ranged from +9.41 to +9.52 m. At a 5% span allowance **none** resolved the height sign. The first window's modeled noise, clock and angular plus exposure contributions were 5.93, 1.50 and 2.00 m before any distance allowance. The example contains no added report noise, but the estimator kept its assumed 3 m noise. Treat the point estimate and the support for its direction separately.
