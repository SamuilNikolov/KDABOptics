# Where flight geometry limits the discrepancy check

A camera can distinguish lateral displacement much more easily than displacement directly toward it. When the aircraft is moving rapidly across the image, clock uncertainty can also explain a large lateral difference. This analytical development study separates those effects from detector misses. The [recorded synthetic study](REPORT_STEPS.md) measures the additional challenge of obtaining and keeping an optical track.

## What is simulated

Use the KDAB circuit trajectories for the C172P, DA42, DA62, A320neo and B739. Sample four interior times for each aircraft in each of eight intervals beginning at rotation, liftoff, crosswind, downwind, base, final, flare and runway exit. Sample uniformly over the middle 80% of the interval. Across 160 stations the full design has four report rates, five measurement settings and ten report cases, giving **32,000 windows**. The same station recurs in all settings. The stations use the same five underlying circuits. Counts are conditional comparisons on this grid and cannot be interpreted as frequencies in normal operations.

The simulated camera origin is copied from a synthetic detail view near the MicaPlex. It has **known correspondence and uninterrupted sight** to one aircraft. The test uses mathematical rays with errors. It does not render images, apply camera field-of-view or occlusion limits, test aircraft classification or measure the effects of weather. A noisy bearing alone cannot reproduce the way rain changes track availability. No surveyed camera position or received radio data enter this experiment.

Positions are sampled at 1, 2, 5 and 10 reports/s with small timing variations. Use the first 30 Hz camera exposure at or after each packet time. The history for estimating earlier noise begins at least 40 reports before the intervention. Active checks run from 8 seconds before the change until 9 seconds afterward. The camera and simulated reports follow the same trajectory. Only the reported position changes. The estimator sees timestamps and measurements. The scorer uses the reference station, injected displacement and timing after the decisions.

| Measurement setting | Assumption |
|---|---|
| Matched | 3 m per-axis standard deviation, correlation 0.9 at 200 ms, 0.02° independent angular noise per axis plus 0.015° fixed alignment noise |
| Larger noise | Double position standard deviation to 6 m |
| Short memory | Change correlation at 200 ms to 0.4 |
| Rough bearing | Triple independent angular standard deviation to 0.06° |
| Time jitter | Evaluate each position at a time offset with 40 ms standard deviation clipped at ±120 ms |

The controls use the same noise draws as the altered packets within each station, rate and setting. Report cases are unchanged noise, a 200 ms delay in the reported state, lateral steps of 5, 10 and 25 m, a vertical step of 10 m, north and east steps of 25 m each, a 150 m radial step and lateral drift of 2 m/s. Step and drift signs alternate by repeat, with different stations for the two signs. Lateral and radial axes follow the instantaneous sightline. World-axis steps stay fixed. A time-shifted report follows the earlier trajectory, so its spatial error depends on motion.

## How to compare results

Four indicators are evaluated on the same paired measurements.

| Column prefix | Decision rule |
|---|---|
| `step` | A local maximum in the quadratic trajectory step score survives a ±250 ms timing allowance. The first guarded peak must put the change at the first displaced report. |
| `adaptive` | Apply the previous [noise adjustment](REPORT_STEPS.md) to the trajectory test. A suppressed earlier peak may change which peak is first. |
| `optical` | The persistent transverse mismatch test crosses its timing-adjusted threshold on two consecutive packets. |
| `scaled` | Also scale the entire optical threshold by the earlier report noise estimate. This conservative variant can penalize camera uncertainty as well. |

The `early` and `alerts` fields count windows with pre-change and post-change responses respectively. The same window can contribute to both. A persistent optical response already active at onset needs a new crossing to count afterward. A `quiet` control has no early or later response. A `paired` response requires that the unchanged counterpart be quiet for that method. Report paired counts against **all stations** as well as quiet controls, since noisy conditions can remove many usable comparisons. No trajectory localization credit is assigned for continuous drift. A timing control is a genuine position discrepancy with a known cause in this simulation.

Use `common` to compare methods on stations with quiet controls in both variants. Count `lost`, `gained` and `both` on that intersection. A smaller alert count on controls alone does not show an improvement. Compare the resulting loss in sensitivity and decision delay.

Trajectory error is the Euclidean difference between the fitted jump and the injected change at the first displaced packet. The vertical column reports absolute error in its up component. Both are conditional on paired localization. The `supported` count additionally requires the measured transverse change to agree with the projected trajectory change. Late optical error uses the median two-component residual error starting five seconds after onset, even without a threshold crossing. For a ramp this includes delay from the trailing average.

The geometry panels use matched measurement noise only. Each panel partitions the same 160 stations per report rate. Range bins split at 1, 2 and 4 km, horizontal aspect at 30° and 150° from nose-on, horizontal speed at 20 and 60 m/s, absolute bank at 10° and height above the camera at 100 m. Exact boundaries enter the upper bin. A banked aircraft can also be far away or moving fast. Differences between these panels are descriptive and do not isolate a single causal effect.

## Measured development results

The [conditions table](metrics/phase_840/conditions.csv) covers all 32,000 analytical windows. Each row below uses 160 paired stations at 5 Hz with matched noise. No unchanged or 200 ms delay control crossed either threshold in this subset. Delay is the median time to a qualifying response among successes. Error is for the estimated **report jump**, including any depth component, conditional on correct localization.

| Report change | Persistent optical responses | Optical delay | Adjusted trajectory localizations | Trajectory delay | Jump error median / p95 |
|---|---:|---:|---:|---:|---:|
| 25 m lateral | 146 | 1.27 s | 153 | 0.67 s | 2.47 / 4.19 m |
| 10 m up | 116 | 2.27 s | 140 | 0.67 s | 2.37 / 3.90 m |
| 150 m along the ray | 0 | — | 160 | 0.67 s | 2.57 / 4.50 m |

At 5 Hz the optical check responded to 4, 63 and 146 of 160 lateral changes of 5, 10 and 25 m respectively. It responded to 98 lateral ramps of 2 m/s. Doubling the rate to 10 Hz improved the 25 m trajectory count to 157 and reduced median jump error to 1.59 m, while optical responses stayed similar at 145. Rate alone did little to remove the geometric limitation.

In the [geometry breakdown](metrics/phase_840/geometry.csv), the 5 Hz optical count for 25 m lateral changes was 28/28 below 1 km and 21/32 at 4 km or more. For 25 m eastward changes the corresponding counts were 17/28 and 5/32. At the 40 banked stations, 27 lateral changes and only four eastward changes registered. Vehicle, phase, speed, range and viewing direction vary together.

Doubling report noise produced 44/160 post-onset responses on unchanged 5 Hz controls. Scaling the optical threshold with prior packet roughness reduced this to 1/160. But when only the error correlation changed to 0.4, the same adjustment cut paired lateral 25 m responses from 144 to 15 despite zero post-onset control responses for either method. A noisy first difference is a poor guide to the uncertainty of a two-second average when errors decorrelate rapidly.

### Audit of optical support for trajectory jumps

A separate [retrospective audit](metrics/support_840/summary.csv) revisited 25,600 step and delay windows across all rates and settings, excluding controls and ramps. It replays the original adjusted decision time on quiet pairs with correct localization and existing optical support. There is no second search for a better peak. This audit leaves the trajectory estimates and the persistent optical test above unchanged.

The original support rule credited 198/3,200 radial changes with transverse agreement even though the simulated shift had no transverse component. The fitted jump and the optical residual share noisy reported positions. A strong overall jump can coincide with similar transverse noise in both estimates. The revised screen requires both the projected jump and the measured transverse change to exceed or equal four times their respective noise scales, with report noise adjusted for scatter. The vector difference must be at most the larger of three nominal report scales and 35% of the projected jump. These are development thresholds.

| Change | Correct paired localizations | Original support | Retained support | Retained with ≤5 m jump error |
|---|---:|---:|---:|---:|
| 150 m radial | 3,200 | 198 | 0 | 0 |
| 25 m lateral | 2,242 | 2,102 | 2,091 | 1,519 |
| 10 m up | 846 | 596 | 589 | 537 |
| 25 m east | 1,792 | 1,269 | 1,029 | 811 |
| 25 m north | 2,323 | 2,076 | 1,953 | 1,441 |

The screen withheld all 198 misleading radial confirmations on this grid, at a cost of 11 lateral and 240 eastward confirmations for 25 m changes. Small projected components are deliberately hard to confirm. Even retained support confirms only consistency in the image plane. It cannot verify range, guarantee a 5 m error bound or identify a cause. A fresh evaluation is needed before selecting this rule for new data.

## Calibrating the optical threshold

[Scale844](metrics/scale_844/summary.csv) replayed all 3,200 development blocks for 128,000 comparisons across four threshold settings. All original nominal and roughness decisions reproduced. The residual method estimates scatter between two adjacent averages of report-to-camera residuals, on the time scale of the detector. It uses only data preceding the active window. The minimum method takes the smaller of this estimate and packet roughness. Both have a floor of one, a ceiling of four and a nominal fallback while warming up.

Each 5 Hz cell below covers the same 160 analytical stations. Quiet means no control response before or after onset. Paired counts require that method's own quiet control. Shared counts restrict the lateral comparison to controls quiet under all four methods.

| Noise | Method | Quiet controls | New control responses after onset | Paired 25 m lateral | Shared lateral | Paired 10 m up |
|---|---|---:|---:|---:|---:|---:|
| Matched | Nominal | 160 | 0 | 146 | 146 | 116 |
| Matched | Minimum | 160 | 0 | 145 | 145 | 114 |
| Double position noise | Nominal | 90 | 44 | 83 | 83 | 75 |
| Double position noise | Roughness | 159 | 1 | 118 | 56 | 14 |
| Double position noise | Residual | 143 | 2 | 97 | 54 | 19 |
| Double position noise | Minimum | 142 | 3 | 110 | 61 | 25 |
| Short memory | Roughness | 160 | 0 | 15 | 15 | 0 |
| Short memory | Minimum | 160 | 0 | 144 | 144 | 109 |
| Timestamp jitter | Roughness | 160 | 0 | 128 | 128 | 33 |
| Timestamp jitter | Minimum | 160 | 0 | 138 | 138 | 92 |

The minimum method recovers lateral sensitivity when packet errors decorrelate quickly. Under doubled noise it still loses 22 lateral detections relative to nominal on the same 90 quiet controls. Counting only new control responses after onset also hides early alarms. In that condition 18 minimum-method controls responded at some point. Longer uninterrupted controls and changing noise levels are needed before recommending a default.

## A worked example

The DA42 crosswind replay below is 1,030 m from the camera, banked 23° and viewed from close to the tail. The aircraft travels almost due east. A 25 m northward change produced a persistent optical response in 1.47 s. A 25 m eastward change produced none. Both displaced the reported trajectory by the same amount, and both produced a guarded trajectory peak after 0.67 s. The 150 m radial change also yielded a trajectory peak without a persistent optical response. A 5 m lateral change triggered neither indicator. This one station illustrates why the direction of displacement matters when quoting thresholds.

## Reproduction

From the project root with the research dependencies available, use a new folder or resume a study with the identical plan. The example below sets a local time limit. A partial run may stop after a completed block. Its interim totals can be unbalanced.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(3).ToString("o")
python -m airwatch.phase_replay DA42 crosswind --hz 5 --condition matched --seed 0
python -m airwatch.phase_campaign "$r/Phase840" --until $until --repeats 4
python -m airwatch.phase_report "$r/Phase840"
python -m airwatch.support_report "$r/Phase840"
python -m airwatch.check_phase
python -m airwatch.check_support
python -m airwatch.scale_campaign "$r/Phase840" "$r/Scale844" --until $until
python -m airwatch.scale_report "$r/Phase840" "$r/Scale844"
python -m airwatch.check_scale
```

Add `--publish <new-directory>` to each report after the 3,200 blocks finish. The checkers verify the committed tables. Preserve a separate prospective split with fresh station and noise draws for decisions frozen after development.
