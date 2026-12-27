# How much does a better camera help at 1 Hz?

In this synthetic test, **halving the uncertainty in the position timestamp from 100 to 50 ms improved the share of shifts measured within 5 m by 8.30 percentage points**. Doubling the pixel width at the original timing uncertainty gained 0.30 points. These comparisons assume the aircraft has already been detected. A longer lens can make a substantial difference to whether a small displacement is visible in the first place.

![Angular size of a ten-metre shift for an A320neo and accuracy across camera and clock settings](Bearing.png)

## What to measure on the roof

Record the time of exposure, the position measurement time if available, and the arrival time of each message separately. Verify how the feed timestamps repeated positions before using the timed estimator. A 100 ms timing error at 70 m/s corresponds to 7 m along the flight path. For the near-head-on approach, pair a wide acquisition view with a narrower runway view if possible. Test both against the same passage. The projections below assume a centred target and say nothing about keeping it in frame.

## How often was the distance right?

The [two-report rule](IMAGE_GEOMETRY.md) uses the camera bearing and the change in reported position relative to integrated velocity. The nominal threshold and assumed 50 ms timing scale stay fixed. Each row has 14,400 controls and 14,400 shifted histories **per direction**. The lens is 60° horizontal. No additional cache delay is applied here. The original hidden age, missing reports, stale data and velocity errors remain.

| Width | Sample jitter | False controls | Supported forward / backward | Within 5 m forward / backward | Within 5 m overall |
|---:|---:|---:|---:|---:|---:|
| 1,920 | 100 ms | 296 | 7,240 / 7,683 | 3,465 / 3,656 | 24.73% |
| 3,840 | 100 ms | 311 | 7,276 / 7,760 | 3,502 / 3,704 | 25.02% |
| 1,920 | 50 ms | 18 | 7,271 / 7,730 | 4,613 / 4,899 | 33.03% |
| 1,920 | 20 ms | 5 | 7,234 / 7,676 | 5,354 / 5,587 | 37.99% |

A supported result requires the first call to match the correct aircraft throughout the comparison, both actual and estimated shifts to exceed 10 m in the right direction, and the paired unshifted control to stay quiet. The last column also requires absolute error at most 5 m and counts abstentions as misses. Mean absolute errors in the files include supported calls only. False control counts apply to whole histories. The thresholds have different false alarm rates here.

Paired changes in the within-5-m rate against the first row, in percentage points with one standard error, were **+7.97 ± 0.36 forward and +8.63 ± 0.29 backward** for the 50 ms clock, versus **+0.26 ± 0.11 and +0.33 ± 0.13** for doubled width. The protected logistic classifier gave the same ranking (+5.63 / +6.55 vs +0.125 / +0.125). Ten blocks of 16 timing seeds quantify timing variation on these same scenes. They cannot quantify uncertainty across new aircraft or airports.

Without a measurement timestamp, even substituting exact actor bearings for recorded image bearings in the [three-report model](IMAGE_LOCAL.md) reduced forward support from 2,244 to 2,168 and gave zero backward support in both cases (broad network, strict worst-case calibration, original cache). Better angular precision alone does not resolve hidden latency. A discrepancy does not establish its cause.

[Clock and lens results](metrics/pulse/image_bearing_trade.csv) · [Paired changes](metrics/pulse/image_bearing_trade_pairs.csv) · [Cache and bearing results](metrics/pulse/image_bearing.csv) · [Paired changes](metrics/pulse/image_bearing_pairs.csv)

## What would a 10 m shift look like?

For an aircraft at range R with radial and transverse unit motion components r and t, the centred pixel offset for signed travel D is `f × |D × t / (R + D × r)|`, where f is focal length in pixels. Take the smaller magnitude over both signs. Three pixels is a descriptive threshold, not a measured detection limit.

| Horizontal view and width | Landing A320neo median across the two clips (px per clip) | A320neo at least 3 px | DA62 at least 3 px |
|---|---:|---:|---:|
| 60° × 1,920 | 0.57 / 0.57 | 0 / 1,873 | 700 / 2,816 |
| 60° × 3,840 | 1.14 / 1.13 | 73 / 1,873 | 2,816 / 2,816 |
| 12° × 1,920 | 3.14 / 3.12 | 1,461 / 1,873 | 2,816 / 2,816 |
| 12° × 3,840 | 6.28 / 6.23 | 1,873 / 1,873 | 2,816 / 2,816 |

The counts combine landings and departures. Each verified detection contributes once, without repeating it for timing seeds. The DA62 passes closer and at a more favourable angle. [Projected offsets](metrics/pulse/image_scale.csv) · [Measured angular errors](metrics/pulse/image_bearing_angles.csv)

## Reproduction and limits

This is a sensitivity study using the [local panel](IMAGE_LOCAL.md) with seeds 886000–886159, ten existing synthetic clips and nine scenarios. **No new 4K video was rendered or classified.** Camera arrivals, track IDs, misses and exposure times stay fixed. The original baseline includes a simulated pointing error. The recorded variant restores the archived rays. For the ideal centre, simulator associations replace only known object directions in the test input. Unassigned clutter keeps its recorded direction. Estimators receive no simulator identities. Other variants use halfway directions or ±0.05° yaw per clip and seed.

The four lens settings add independent Gaussian errors to the ideal directions, one pixel RMS on each local axis with scale `2 tan(horizontal FOV / 2) / width`. They share the same random draws. This does not model changing recognition quality, field coverage, occlusion or inference speed. Sample clock errors use clipped Gaussian draws and 10 ms rounding. An exact sample epoch is a diagnostic. The broader comparison also tests cache stalls and a 300 ms clock jump.

Use the local camera cache and existing panel with fresh output paths. Only aggregate files are public. The figure can be regenerated directly from the public tables using Matplotlib.

```powershell
$r = "Results/Recognition/weather"
$d = "$r/Forward10"
python -m airwatch.image_bearing_results "$d" "$r/Cadence836" "$d/image_bearing.csv" "$d/image_bearing_pairs.csv" "$d/image_bearing_angles.csv"
python -m airwatch.image_scale "$r/Cadence836" "$d/image_scale.csv"
python -m airwatch.image_bearing_trade "$d" "$r/Cadence836" "$d/image_bearing_trade.csv" "$d/image_bearing_trade_pairs.csv"
python -m airwatch.image_bearing_chart docs/metrics/pulse "$d/Bearing-replay.png"
python -m unittest airwatch.test_image_bearing
```

On 27 December 2026 UTC the bearing comparison ran 06:50:50–06:53:05, projection 06:51:37–06:51:40 and clock comparison 06:54:02–06:54:38. The projection overlapped the first run. Each replay history spans up to 16 simulated seconds.
