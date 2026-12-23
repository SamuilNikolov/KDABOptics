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

## Matched recording protocol

Components863 uses 24 earlier 720p image tracks and the twelve simulated report draws per clip from Elevation857. Nine shared interventions must exactly reproduce the earlier six-second bearing-height outputs. Components864 replays the four native Diamond trajectories at two resolutions, with five appearance treatments and two image analyzers. Those 80 optical inputs share the Pose843 report draws across treatments. Repetitions, coatings and analyzers of one pass provide paired comparisons, not additional flights.

The endpoint is report index 73 at 5 Hz, measured near 14.64 s in a 16 s recording. Each 6 s history must start after the intervention at 7 s. Both sets use the same eleven settings. They include unchanged reports, delay, signed height at 10 and 25 m, horizontal depth at 150 and 500 m, and combined errors. All spatial signs reverse on alternate draws. A depth intervention follows the true horizontal viewing direction. The estimate uses the measured azimuth, so any angular mismatch also enters the nominal dose error.

A paired hit requires a correct signed measurement and a verified quiet result with the other component held constant. The delay-only condition is a nuisance control. All opportunities remain in the denominator, including missing links and unknown references. Span verification covers the bearing history and the extra preceding 2.5 s of observations that may influence the width fit. Reference trajectories never enter the measurement. They assess errors only after the result is fixed.

The audit checks every retained bearing and distance against known simulator geometry. A window passes the two optical assumptions only if its worst angular error is at most 0.05° and its worst distance error relative to the measured distance is within the stated fraction. The audit does not test noise, speed or clock assumptions. The measurements remain in the table whether or not the assumptions hold.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m airwatch.span_component_campaign cadence "$r" "$r/Components863" --until $until
python -m airwatch.span_component_report cadence "$r" "$r/Components863" --publish "$r/Components863Tables"
python -m airwatch.span_component_campaign native "$r" "$r/Components864" --until $until
python -m airwatch.span_component_report native "$r" "$r/Components864" --publish "$r/Components864Tables"
```

## Components863 results

[3,168 development windows](metrics/components_863/summary.csv) reproduced the shared bearing estimates. Counts below are paired signed detections out of 288 opportunities per shift. False signs use the verified control denominator. The height control has a pure 500 m ground error. The depth control has only report noise.

| Method and allowance | 10 m up | 25 m up | False height / 212 | 150 m depth | 500 m depth | False depth / 220 |
|---|---:|---:|---:|---:|---:|---:|
| Bearing, 50 m ground | 195 | 198 | 108 | — | — | — |
| Span, 5% | 106 | 198 | 0 | 59 | 125 | 88 |
| Span, 10% | 73 | 198 | 0 | 72 | 180 | 23 |
| Span, 20% | 32 | 198 | 0 | 35 | 146 | 0 |

The span path removed these false height signs while retaining the 25 m paired count. A 10 m sign was much harder to establish. Even at 20% only 182/211 verified 10 m windows met both optical assumptions, including 24 of 32 paired signs. Do not use the simulator audit as an input gate.

Depth has a substantial scale bias. In unchanged reports, median signed depth error was +88.13 m, with median absolute errors of 105.27 m on departures and 78.93 m on landings. At 5% just 36/220 met the optical limits. Increasing the allowance initially raises the 500 m paired count because more matched controls become quiet. At 20%, 185/220 met both limits and 119 of 146 paired 500 m measurements met them. A quiet control does not establish reliable range.

Recheck with `python -m airwatch.check_span_components cadence`.

## Components864 results

[10,560 native Diamond windows](metrics/components_864/summary.csv) compare resolution and estimator on four shared flight paths. Each row has 240 opportunities per condition. Error and assumption checks below refer to verified unchanged depth estimates. Paired counts use a 10% allowance.

| Input | Verified unchanged | Median absolute depth error | Within both optical limits | Paired 150 m | Paired 500 m |
|---|---:|---:|---:|---:|---:|
| 720p guarded | 150 | 81.01 m | 0 | 77 | 134 |
| 720p rank | 149 | 41.10 m | 81 | 75 | 145 |
| 1080p guarded | 180 | 55.90 m | 56 | 98 | 148 |
| 1080p rank | 116 | 12.75 m | 116 | 71 | 77 |

The lowest error belongs to the smallest verified subset. The 1080p guarded path retained 64 more unchanged estimates than 1080p rank. At 10% there were no verified false depth signs on unchanged reports in any of the four rows. Yet none of the 720p guarded unchanged windows satisfied both optical assumptions. The quiet count alone would miss this problem. At 20% all four rows met both limits on verified unchanged windows, but neither 1080p path retained a paired 150 m sign.

A pure 500 m depth shift produced zero verified span-based height signs in all four rows at both 10% and 20%. The 20% setting yielded 127, 136, 115 and 61 paired 25 m height signs respectively. The [depth change experiment](DEPTH_CHANGE.md) checks whether earlier history can reduce the observed range bias. Recheck with `python -m airwatch.check_span_components native`.
