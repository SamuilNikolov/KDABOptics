# How much displacement is supported by one camera?

A camera and a report can disagree by a measurable distance across the sightline even when the camera cannot determine depth. The useful outputs are signed right and up components, a range of plausible **transverse magnitudes**, and a record of whether the interval includes zero. These quantities refer to a short rolling average. Camera up differs from altitude, and a lower bound of zero leaves agreement possible.

## Geometry

For each active window take the mean of the reported displacement from the measured ray, expressed in the local right and up axes at each packet. Call the mean y. Approximate optical motion v from the change in unit bearings divided by the time span, projected at the latest ray and scaled by reported range. As the allowed timing shift varies from −b to +b, the possible centers y − vτ trace a line segment. Expand it by a disk of radius r to allow for measurement noise.

* The lower magnitude is the closest distance from the origin to the segment, minus r, floored at zero.
* The upper magnitude is the larger distance to either endpoint, plus r.
* Each signed component ranges from its mean minus the absolute motion allowance and r to its mean plus those terms. The component box includes corners outside the joint region. Test containment with the distance to the segment.

For example, a mean of +10 m right and −4 m up, optical velocity of +20 m/s right, ±250 ms time uncertainty and a 2 m disk radius gives a right interval of 3 to 17 m and an up interval of −6 to −2 m. The magnitude ranges from 4.40 to 17.52 m. The line segment represents one common timing shift **within each averaging window**. Separate windows may admit different shifts. The [longer clock comparison](CLOCK_AMBIGUITY.md) tests a single offset across a longer interval.

This model uses the report for range scaling. A radial error can affect that scale while leaving the optical bearing unchanged. The calculation does not supply independent depth or identify the source of a discrepancy.

## Local streaming example

The command below reads [mixed arrival events](DELIVERY.md) from a file, retaining the existing trajectory and bearing checks. It emits JSONL per camera frame with a `region` inside each newly available target report. To use a live local pipeline omit `--events` and provide the same events, including timer ticks, on standard input. Use an unused output filename for the event generator.

```powershell
$r = "Results/Recognition/weather"
python -m airwatch.delivery_replay "$r/SingleOffset835" --profile prompt --seed 0 --output "$r/region-input.jsonl"
python -m airwatch.region_stream --events "$r/region-input.jsonl" --id S04 --hold-ms 250 --report-hz 5 --method nominal --bound 0.25 --multiplier 4
```

Only a `measured` region has magnitude limits. `center_m` gives mean signed right and up, `lower_m` and `upper_m` bound its magnitude, and `component_low_m` and `component_high_m` bound each component separately. `persistent` requires two consecutive regions with a positive lower limit. A gap exceeding 1.5 report periods, invalid position, lost observation or change of optical link restarts this check. The separate trajectory peak uses its own gap budget. The timing allowance supplied with `--bound` affects only the new region.

The `nominal` method needs no prior noise calibration. The optional `roughness`, `residual` and `minimum` methods withhold a decision until the chosen estimates exist. This exposes a cost that matters for short clips. Unavailable or warming comparisons cannot count as agreement.

In the [A320neo demonstration](DISPLACEMENT.md), a 25 m north and 10 m up report shift lasted from 4 to 12 s in the unchanged synthetic imagery. The local CLI reproduced the in-memory replay for 474 exposures and 80 reports. The first persistent nominal result reached the consumer at 5.26 s, 1.26 s after onset. In the 30 reports from 6 up to 12 s, the median signed components were +24.11 m right and +9.98 m up. The median lower and upper limits were 13.86 and 38.36 m. The true transverse magnitude had a median of 25.82 m. This is one illustrative replay with otherwise exact reports and a nominal 3 m uncertainty assumption.

The roughness method first responded at 6.06 s. The minimum method responded at 11.86 s. The residual adjustment alone gave no persistent response. It produced only three measured regions during the settled interval, scaling the noise by a median factor of 3.51 as earlier windows included the step. This example illustrates why a scale inferred from recent history can hide the very discrepancy under study.

## Development protocol

The study reuses the [analytical circuit geometry](PHASE_SENSITIVITY.md) and the same 5 Hz measurement model. There are five aircraft, eight phases, eight stations per aircraft and phase, five measurement conditions, ten report cases, two timing allowances and four ways of scaling the noise. These yield 128,000 comparisons, with 45 overlapping two-second averages in each nine-second evaluation. All use a continuous known correspondence, including during turns. There is no visibility simulation or image recognition here.

Use a default radius of four times the modeled standard deviation. Combine nominal 3 m position uncertainty with correlation 0.9 at 200 ms, independent 0.02° angular noise and 0.015° common alignment error. Compare the nominal model with three adjustments from earlier measurements. The roughness adjustment measures report scatter about local constant motion. The residual adjustment uses differences between adjacent averages of transverse residuals. The minimum adjustment takes the smaller of the two factors. Each factor stays in [1, 4]. Earlier history moves forward with each packet, so sustained interventions can affect later uncertainty estimates.

All estimators finish before scoring uses the injected change. The target for each window is the mean of the injected right and up components in the true local axes over exactly the same packet timestamps. Pre-change samples contribute zeros. The delay control uses zero **spatial** translation because all its discrepancy comes from time. A radial intervention also has zero true transverse change. Full coverage requires containment of all 45 target vectors. A violation of vector containment need not imply a failure of the coarser magnitude bounds.

## Calibration and interpretation

For each timing allowance and scaling method, use the first four development draws to set one empirical radius multiplier. At each of 160 stations take the largest required multiplier over all 45 windows, both unchanged and 200 ms delayed controls, and all five measurement settings. Sort the 160 maxima and take the 153rd smallest. This makes poor performance under one noise condition visible in calibration. No condition label selects a threshold at inference.

Compare that multiplier with the fixed value of four on the next four development draws. These draws use the same five underlying paths. They are a diagnostic split, with no claim of statistical independence, prospective validation or 95% field coverage.

| Output | Reading |
|---|---|
| `fixed_covered`, `tuned_covered` | Stations with all 45 vectors covered at the corresponding multiplier |
| `violations`, `low_failures`, `high_failures` | Counts of uncovered vectors, excessively high lower bounds and excessively low upper bounds at the fixed multiplier |
| `alerts` suffix | Stations with zero outside the region on two consecutive post-onset comparisons |
| `paired` suffix | Same, also requiring no such response on the paired unchanged replay |
| `late_lower_m`, `late_upper_m`, `late_truth_m` | Per-station median magnitude limits at the fixed multiplier and corresponding target magnitude, from five seconds after onset |
| `late_error_m` | Median Euclidean error of the two-component mean before timing adjustment |
| `fixed_delay_s` | Exposure time since intervention at the first qualifying second vote among paired fixed-threshold responses |

Each table row covers 160 stations. Reported percentiles summarize station statistics, not individual packet errors. Separate the coverage cost of narrow bounds from the detection cost of wide ones.

## Reproduction

Run from the project root in the local research environment. The worker can resume an unchanged plan and checks its deadline between blocks.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m airwatch.region_campaign "$r/Region847" --until $until
python -m airwatch.region_report "$r/Region847" --publish "$r/Region847Tables"
python -m airwatch.region_stations "$r/Region847" --publish "$r/Region847Stations"
python -m airwatch.check_region
python -m airwatch.check_stations
```

### Diagnostic results on analytical rays

The [condition tables](metrics/region_847/summary.csv) show why looking at a single noise setting can be misleading. With ±250 ms timing allowance and the fixed nominal radius, unchanged reports triggered zero persistent alerts on the 160 matched stations and 60 on the same stations with double the report noise. Minimum scaling reduced the latter count to two. Using only packet roughness reduced it to zero, but under short-memory noise that method found only 18 of the 160 lateral changes of 25 m. Minimum scaling found 145 there.

The [joint station comparison](metrics/stations_847/summary.csv) sets a stricter test across **all five noise settings**. Each row has 160 diagnostic stations and ±250 ms time allowance. Quiet requires both unchanged and 200 ms delayed controls to stay free of persistent alerts under all settings. Coverage requires all 45 targets in each of the 50 case and noise combinations at a station. A response counts only if the controls stayed quiet and the change was detected under every noise setting.

| Scaling | Multiplier | Quiet | Covered | 25 m lateral | 10 m up | 2 m/s drift |
|---|---:|---:|---:|---:|---:|---:|
| Nominal | 4 | 91 | 87 | 82 | 62 | 39 |
| Nominal | 5.590 | 148 | 147 | 124 | 1 | 25 |
| Roughness | 4 | 159 | 158 | 18 | 0 | 0 |
| Residual | 4 | 158 | 155 | 103 | 28 | 16 |
| Minimum | 4 | 158 | 154 | 122 | 34 | 19 |
| Minimum | 3.568 | 150 | 147 | 123 | 53 | 35 |

At minimum scaling, lowering the multiplier gained just one robust lateral response while eight more stations had a control alert. It helped smaller vertical changes and drift. The fixed multiplier of four with minimum scaling is a candidate for longer validation. This comparison assumes continuous association and enough prior history to initialize both scale estimators. The short image replay below tests how much coverage remains without those assumptions.

The archived [station extrema](metrics/stations_847/stations.csv) allow an independent check of calibration and joint counts. The controls and interventions share the same underlying draws. The 2,250 comparisons within a station are highly dependent.

## Recorded optical replay

The companion study uses the 24 stored camera tracks and 12 report draws from the 5 Hz cadence test. It evaluates the same ten report cases as the [recorded clock comparison](CLOCK_AMBIGUITY.md#fixed-endpoint-on-recorded-imagery), including 200 ms delay plus northward translation. It holds the radius multiplier at four and the clock allowance at ±250 ms, with no extra transport delay. The four scaling methods operate continuously from the beginning of each 16-second clip. No reference labels are provided to the optical association or uncertainty estimator.

After inference, the scorer examines every packet-bearing observation in the current rolling average. An unknown reference or a different aircraft withholds measurement credit. Crediting a persistent alert also requires correct attribution for the preceding vote. The first unsupported response cannot be replaced by a later one. Evaluate missed measurements separately from regions that were measured and failed containment. A replay with no eligible samples supplies no evidence for coverage.

The post-change denominator is 45 packets per method and case, including late and unavailable packets. The last four seconds contain 20 nominal opportunities for the settled statistics. Their medians use only available, verified measurements. The comparator receives seven seconds of pre-change history, which can be shorter than the calibration period. Compare the counts of eligible samples before comparing median width or detection sensitivity.

| Column | Unit and denominator |
|---|---|
| `verified` | Individual post-change packets with verified optical support across the rolling average |
| `uncovered` | Verified packet averages whose two-component target falls outside the joint region |
| `eligible` / `available_covered` | Replays with any verified measurement / those covering every available target |
| `complete` / `fully_covered` | Replays with all 45 measurements verified / those also covering all 45 targets |
| `settled` / `settled_samples` | Replays with a verified late measurement / total verified late packets |
| `quiet` | Paired unchanged replays with at least one verified measurement and no early or later response |
| `confirmed` / `paired` | Replays with a verified first response / those also having a quiet unchanged replay |

A replay can cover all of its available targets while missing most of the aircraft pass. For complete-pass performance divide `fully_covered` by `windows`. Use `fully_covered` divided by `complete` only to discuss coverage conditional on uninterrupted verified support.

```powershell
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m airwatch.recorded_region_campaign "$r/Cadence836" "$r/RecordedRegion848" --repeats 12 --until $until
python -m airwatch.recorded_region_report "$r/Cadence836" "$r/RecordedRegion848" --publish "$r/RecordedRegion848Tables"
python -m airwatch.check_recorded_region
```

### What survives on short image tracks

The [recorded synthetic results](metrics/recorded_region_848/summary.csv) cover 11,520 comparisons. With nominal scaling, a 25 m lateral shift triggered a verified paired response in 288/288 replays. Only 133 provided uninterrupted verified measurements across the whole evaluation. These answer different questions. A few good observations can expose a disagreement even when a full position history is unavailable.

| Scaling for 25 m lateral | At least one measurement | All 45 verified | Paired detections | Within 2 s | Median paired delay |
|---|---:|---:|---:|---:|---:|
| Nominal | 288 | 133 | 288 | 211 | 1.27 s |
| Roughness | 272 | 128 | 266 | 183 | 1.44 s |
| Residual | 154 | 0 | 136 | 0 | 4.65 s |
| Minimum | 154 | 0 | 146 | 0 | 4.65 s |

At nominal scale, median settled lower and upper limits were 13.04 and 37.48 m on the 265 lateral replays with late measurements. The 10 m vertical shift gave 249 paired responses, 68 within two seconds, with a median delay of 2.48 s. The 2 m/s lateral drift gave 251, with a median delay of 7.05 s. No unchanged, delayed-only or radial-only replay had a confirmed response at nominal scale.

The minimum method spent 7,108 of the 12,960 lateral opportunities calibrating. Its advantage on uninterrupted analytical tracks does not justify waiting for calibration on these clips. A useful next comparison is to switch from an explicitly provisional threshold to adaptive scaling when enough history exists, measuring the cost of startup alarms on long controls.
