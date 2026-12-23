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
```

Add `--publish <new-directory>` to the report after the 3,200 blocks finish. Preserve a separate prospective split with fresh station and noise draws for decisions frozen after development.
