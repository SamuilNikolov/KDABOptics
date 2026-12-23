# Can a delayed ADS-B feed explain the apparent displacement?

The [follow-up study](SPARSE_RESULTS.md) compares first and updated displacement estimates at 1 Hz, tests forward and backward changes and separates camera evidence from velocity consistency.

**Use one distinct position per second as the baseline.** Buffer the camera directions and compare the position with the exposures it could represent. At 1 Hz, adding one second of cache delay produced false alerts on 55 of 192 clean synthetic replays when we compared at arrival. Preserving the original position timestamp brought that count to zero. The cache still cost a second of response time.

[Protocol](FRESHNESS_PLAN.md) · [Summary CSV](metrics/freshness_927/summary.csv) · [Individual outcomes](metrics/freshness_927/outcomes.csv.gz) · [Implementation](../airwatch/freshness.py)

![Effect of distinct fix rate and hidden age on verified alerts and false alerts in KDAB simulations](metrics/freshness_927.png)

## What changes with faster reports?

The main case uses 350 ms median base network delay with occasional 800 ms spikes, 15% random loss and 12% repeats among delivered packets. From second seven onward each position is 500 ms older than its timestamp suggests. The receiver allows up to 600 ms of hidden age. The matched controls have identical delivery, errors and hidden age. Only the test reports receive a persistent 25 m shift left or right across the view.

| New fixes/s | Verified by 9 s | Verified by 2 s | Median / 95th delay | Within 5 m | Wrong identity at first alert | Clean alerts |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 160/192 | 59/192 | 2.20 / 4.04 s | 88/192 | 2 | 0/192 |
| 2 | 172/192 | 149/192 | 1.40 / 2.55 s | 108/192 | 5 | 0/192 |
| 5 | 176/192 | 175/192 | 0.83 / 1.38 s | 113/192 | 6 | 0/192 |
| 10 | 175/192 | 175/192 | 0.73 / 1.03 s | 114/192 | 6 | 0/192 |

Moving from 1 to 5 Hz gained 22 verified detections and lost six on the same trials. The net improvement was 8.3 percentage points. Detection within two seconds rose by 60.4 points. Going from 5 to 10 Hz saved another 0.10 s at the median with no increase in the number caught within two seconds. More frequent polling of a cached fix cannot produce these gains.

**How to read the scores.** Each row uses the same 24 simulated camera clips with eight new report histories per clip. Each clip lasts 16 s. The observer sees only delivered packets and optical tracks. We check the first alert against simulator identities afterwards. Credit requires a verified link, no early alert and a silent paired control. All misses and unverified links stay in the denominator. At 1 Hz, 162 first alerts included two wrong identities. Of the 30 silent cases, 28 lacked even two eligible reports. A quiet run can mean insufficient evidence.

Delay runs from the injected change until the first verified decision, conditional on success. It includes simulated delivery and buffering, excluding image processing and computation. “Within 5 m” requires a verified alert and a first signed right/up vector within 5 m of the injected lateral vector. At 1 Hz the median vector error among verified hits was 4.55 m and the 95th percentile was 8.92 m. Only 36/192 were both within 5 m and delivered within two seconds. Timing alone does not bound all displacement errors. The reported timing interval included the true 25 m in 122/160 verified cases.

## What fails at 1 Hz?

| Condition | False alerts on clean replays | Verified 25 m shifts | Median delay | Within 5 m |
|---|---:|---:|---:|---:|
| Local delivery | 0 | 161 | 1.71 s | 120 |
| Network, accurate timestamp | 0 | 161 | 2.21 s | 120 |
| Network plus 1 s cache, accurate timestamp | 0 | 161 | 3.21 s | 120 |
| Network, 0.5 s hidden age | 0 | 160 | 2.20 s | 88 |
| Same with 2 s outage at onset | 0 | 152 | 4.18 s | 82 |
| 1.4 s hidden age, 0.6 s allowed | 1 | 138 | 2.26 s | 15 |
| Same inputs, 1.5 s allowed | 0 | 142 | 2.24 s | 15 |

Each count is out of 192. With a two-second outage the shorter association memory caught zero verified shifts on these same trials. Retaining the established optical link through a short report gap recovered 152. No report generated during the outage supplied evidence. With 0.5 s hidden age, landing clips yielded 95/96 verified detections and departures 65/96. The latter accounted for 27 of the 28 cases with fewer than two eligible comparisons.

**Magnitude and direction matter.** With 0.5 s hidden age, 1 Hz caught 4/192 lateral shifts of 10 m, 165/192 of 50 m and 167/192 vertical shifts of 25 m. A 10 m shift sits below the 12 m decision allowance. All 192 radial shifts of 150 m stayed silent. One camera cannot recover an arbitrary range error from the bearing alone.

**Fast crossings expose a timing ambiguity.** Six separate analytical paths with eight draws each test 15, 40 and 70 m/s crossings at two distances. At 70 m/s half a second is 35 m of travel. A shift along that motion can look exactly like an older position. With 0.5 s hidden age, timestamp-only matching falsely alerted on 30/48 clean crossings. The 0.6 s allowance reduced that to 0/48, but only 32/48 shifted cases were verified and two were within 5 m. Increasing to 5 Hz still verified 32/48.

With 1.4 s hidden age and the default allowance, **44/48 clean crossings triggered a false alert**. A 1.5 s allowance prevented all 44, at the cost of substantial ambiguity. Only 24/48 shifted cases were verified and none was within 5 m. Even in the camera clips, underestimating that age produced one false alert at 1 Hz and ten at 10 Hz. Measure source timing before relying on higher rates.

These are development results from reused simulator clips and generated histories. The network parameters are assumptions. Zero observed false alarms does not establish a field false-alarm rate. The comparator flags disagreement and cannot attribute spoofing, jamming or another cause. On the roof, record exposure time, position measurement time, feed snapshot time and local arrival on a common clock. Estimate the age distribution and clock offset on clean traffic, then freeze the settings and evaluate on separate flights. Report false alerts per observed hour, time without a valid association and detection delay separately.

## Run the 1 Hz comparison

From the repository root in the [Airwatch environment](RECOGNITION.md), use an unused export filename.

```sh
python -m airwatch.freshness_demo --clip squall --export onehz.jsonl
python -m airwatch.freshness --id S04 --events onehz.jsonl
python -m airwatch.freshness_demo --clip heavy
```

The portable squall clip is a separate example. The A320neo report changes 25 m north and 10 m up at 4 s. With two missing reports and 14 repeated snapshots the first alert arrives at 6.19 s and measures +24.00 m right and +9.77 m up in the camera plane. The heavy-rain example stays silent on the DA42 range change.

The new comparator accepts the [mixed JSON lines protocol](INTEGRITY.md) on standard input or from a file. The earlier 5 Hz research tools remain available. Select one aircraft with `--id`. The defaults are `--report-hz 1 --uncertainty-ms 600`.

* Order events by `arrival_s` on a shared clock in seconds. Send `tick` events regularly during silence and after the final arrival to release pending decisions. At equal times put the tick last. There is no implicit flush at end of input.
* A `frame` carries exposure time `data.t`, a stable camera `epoch` and `observations` with `track`, `eye_enu` in metres and unit `ray_enu`. Include blank frames. Change the epoch after a camera reset.
* A `report` carries `id`, snapshot `t`, `lon`, `lat` in degrees and ellipsoid height `h` in metres. Preserve `position_t` for each cached position. The comparator requires `position_t <= t <= arrival_s` and assumes `t` is the position time when `position_t` is absent. Set `position_valid` to false for an unavailable fix. Do not substitute a poll time for an unknown measurement time.
* Override hidden age per fix with `age_uncertainty_s`. This allows an earlier measurement only. If age cannot be bounded, withhold the comparison. An allowance over 2 s or a decision more than 3 s after the fix results in rejection. Optional `velocity_enu_mps` or `ground_speed_mps`, `track_deg`, `vertical_speed_mps` support a display prediction. Acceleration is estimated from consecutive velocities when available. Predictions never count as observations.
* The receiver waits until at least 160 ms after the position timestamp and 60 ms after arrival. It buffers up to six seconds of camera directions. It tests every plausible exposure, allowing 90 m/s for gaps between samples. The nominal right/up vector is measured at the reported time. The magnitude interval covers timing and sampling under that motion assumption and excludes position noise, calibration and identity error.
* Two consistent observations establish a link. Two distinct discrepancies at least 180 ms apart in compatible directions must exceed the allowance across the whole time window. Old or repeated snapshots cannot vote again. A long gap clears votes. With continuous optical tracking the established link can survive a report gap of up to 4.25 s. A competing candidate, camera change or visual gap over 250 ms breaks that continuity. Check `status`, pending counts and stream health before interpreting silence.

## Verify or rebuild

```sh
python -m airwatch.freshness_report
python -m unittest airwatch.test_freshness airwatch.test_freshness_trials
python -m airwatch.freshness_figure
```

The first command needs only standard Python. It checks the archived hashes, verifies complete matched groups and rebuilds the summary from all 161,280 outcomes. The figure requires Pillow. The archive contains 240 clip and seed combinations × 7 profiles × 4 rates × 6 cases × 4 methods. It does not contain 161,280 independent flights.

To regenerate all trials, use the original local Cadence836 observation cache matching the [source manifest](metrics/cadence_836/manifest.json) and new destination directories. The full observation cache is separate from the portable examples and the committed outcomes.

```sh
python -m airwatch.freshness_trials Results/Recognition/weather/Cadence836 Results/FreshnessNew
python -m airwatch.freshness_report --source Results/FreshnessNew --publish Results/FreshnessTables
```
