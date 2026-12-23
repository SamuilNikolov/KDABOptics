# When can a growing position error be measured?

A [short discrepancy test](REPORT_STEPS.md) gave the camera nine seconds after an abrupt or growing change. At 2 m/s the discrepancy could only reach 18 m during that test. Here the camera observes a target for a full minute after the change. The aim is to distinguish detection of a growing difference, measurement of its size and estimation of its growth rate.

## Scope and design

Ramp860 uses analytical rays, a fixed camera and an assumed uninterrupted, correct link. It tests a monitor after association. It cannot measure association failure, real image recognition or weather visibility. The trials reuse development geometry and generate new sensor noise. The later prospective split remains separate.

Four signed draws for five aircraft and eight onset phases give 160 stations per setting. Each station has 36 seconds of prehistory and 60 seconds of observation after onset. The 5 Hz position reports have small timing jitter. The 30 Hz camera supplies the first exposure on or after the report. Trials can cross flight phases and the cyclic boundary of a simulated path. Phase identifies the onset only.

The matched setting uses 3 m position noise per axis correlated at 0.9 per 200 ms, 0.02° independent angular noise and 0.015° shared alignment uncertainty. Alternatives double report noise, change it between 3 m and 6 m every 30 seconds with a randomized phase, or triple independent angular noise. The combined setting uses switching noise, noisier bearings and bounded timing jitter. All interventions at one station reuse identical underlying draws and sightlines.

- Lateral discrepancies grow across the instantaneous sightline at 0.25, 0.5, 1 or 2 m/s.
- Vertical errors grow at 0.5 or 1 m/s. East and north offsets grow at 1 m/s.
- One trial combines 1 m/s lateral growth with a 200 ms shift of the position sampling time.
- Controls include unchanged noisy reports, a 200 ms timing step alone and 2.5 m/s of radial growth. The radial discrepancy approaches 150 m while leaving the projection on the exact ray unchanged. A radial response receives no optical detection credit.

The two-second position comparison uses five [noise rules](RAPID_SCALE.md). The [trend comparator](TRANSVERSE_TREND.md) fits 8, 16 and 30 seconds of the same residuals. The monitor sees no event boundary, flight state, noise setting or displacement label. It uses every report for position and fits a slope once every five consecutive reports. Each response requires two successive votes. This gives the two channels different decision cadences. Final rate estimates are compared with least-squares slopes of the injected transverse components over the identical timestamps. A fixed world direction and a moving image axis need not have the same rate.

## Scoring

A raw response counts any active decision during the observation minute. A paired detection requires no prior response and a quiet matched control throughout the full minute. The combined delay and drift case uses the delay-only control. The post-onset report time determines inclusion and the exposure time determines detection delay.

The first alert records the injected 3D magnitude and its visible transverse magnitude at that report. Error against the **mean** of the exact projected changes over the observation window measures estimation quality. Error against the **current** projected change includes the delay from smoothing. Percentiles of both are conditional on paired detection. Neither magnitude is estimated depth. The deadline counts retain the denominator of all attempted windows, including misses.

For the trend comparison, the two channels must both have quiet controls to credit an incremental gain. The comparison counts position alone, trend alone, both or neither. Lead times include only cases where both fired and the trend led. End-window rate errors include every fit. Half-plane agreement means the estimated and true transverse slopes have positive dot product and the true magnitude is at least 0.1 m/s. It cannot identify aircraft heading or distinguish the cause of a discrepancy.

## Local reproduction

Use the research dependencies and existing circuit files. Run one campaign at a time. The worker checks the deadline between jobs and can resume the same unmodified plan.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(2).ToString("o")
python -m airwatch.ramp_campaign "$r/Ramp860" --until $until
python -m airwatch.ramp_report "$r/Ramp860" --publish "$r/Ramp860Tables"
```

## Development results

[Position measurements](metrics/ramp_860/positions.csv) and [trend measurements](metrics/ramp_860/trends.csv) cover 9,600 analytical cases. Every row below represents **160 onset stations** for the Fast position rule. Counts require quiet paired controls. Median times and displacements use detected trials only. Combined adds switching report noise, rougher bearings and jitter.

| Growth | Matched by 10 s | By 30 s | By 60 s | Median time | Median visible shift at alert | Combined by 60 s |
|---|---:|---:|---:|---:|---:|---:|
| Lateral 0.25 m/s | 1 | 14 | 118 | 43.27 s | 10.81 m | 53 |
| Lateral 0.5 m/s | 1 | 88 | 150 | 27.47 s | 13.73 m | 123 |
| Lateral 1 m/s | 4 | 147 | 160 | 15.87 s | 15.85 m | 158 |
| Lateral 2 m/s | 103 | 160 | 160 | 8.87 s | 17.69 m | 160 |
| Vertical 0.5 m/s | 1 | 146 | 160 | 22.05 s | 10.89 m | 137 |
| Vertical 1 m/s | 32 | 160 | 160 | 12.67 s | 12.59 m | 160 |
| East 1 m/s | 0 | 96 | 143 | 25.47 s | 13.64 m | 114 |
| North 1 m/s | 1 | 136 | 156 | 17.87 s | 14.80 m | 141 |

At 1 m/s lateral growth, the median error of the two-component mean at the first response was 3.11 m in the matched condition. With a simultaneous 200 ms timing step it grew to 4.76 m. Fast responded on 1/160 delay-only controls in the matched condition and 2/160 in combined. Neither setting produced Fast position alerts on unchanged or purely radial growth. A radial discrepancy approached 150 m without showing up as a transverse shift.

In combined conditions at 0.5 m/s lateral growth the nominal rule responded in all 160 windows, but just 29 had quiet controls and prehistory. Fast retained 123 paired responses, Peak 116 and Buffered 100. Raw detections alone would favor the rule with the greatest contamination from control alarms.

### When the slope helps

For 1 m/s lateral growth, the median error of the transverse growth vector under matched noise fell from 0.73 m/s at 8 seconds to 0.30 at 16 seconds and 0.14 at 30 seconds. The 30 s p95 was 0.29 m/s, rising to 0.54 in combined conditions. These are **end-window errors**, measured even when no alarm fired. They describe the discrepancy slope, not the aircraft velocity.

Allowing a clock step removed all 18 of the matched Fast 30 s trend responses on delay-only controls. The price was lower sensitivity. At 0.5 m/s lateral growth it reduced paired responses from 132 to 62. With a common clock the trend found seven additional cases beyond position on common quiet controls, and led by a median 7.4 s in 30 cases where both fired and trend was first. With the step allowance it added zero cases and led in five. Combined conditions still gave four trend alarms on each of the unchanged and delay-only controls. Preserve the slope as a separate measurement.

Run `python -m airwatch.check_ramp` to reconcile the tables. The first export failed this check because the quiet column of delay-only rows had used the unchanged control. The corrected export uses each control's own quiet count. The raw receipt digest, all intervention results and all measurements are unchanged.
