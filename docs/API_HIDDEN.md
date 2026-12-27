# How much can a 1 Hz API and one camera recover on their own?

The [follow-up on temporary delays](TRANSIENT.md) isolates a transfer failure, compares new screens and adds a separate replay with uncertainty intervals.

**On 2,378 first alerts, mean absolute error fell from 40.08 to 15.66 m with a robust regression.** The paired reduction was 24.42 m (SE 1.72). The number within 5 m rose from 448 to 490. That smaller gain of 1.77 percentage points (SE 2.19) is inconclusive. Only 2,378 of 32,400 synthetic histories triggered this comparison, including two unshifted controls. This is conditional accuracy.

The [previous timing experiments](COUNTER_CLOCK.md) added sample clocks. This replay uses the API's own comparison time and positions, reported velocity and already delivered camera observations. No matched receiver, position token or original state sample time enters the estimator. The ten held clips are synthetic. No operational or rooftop accuracy follows from this experiment.

[First estimates](metrics/pulse/api_amount_first.csv) · [All detector results](metrics/pulse/api_hidden.csv) · [Frozen estimators](metrics/pulse/api_hidden.json) · [Regression](metrics/pulse/api_amount.json)

## Same first alert, six estimates

The [extended two-fix rule](BLIND_DIRECTION.md) freezes the first observation whose signed lower estimate has magnitude above 10 m. Every estimator uses the same first observations, including wrong reports. Estimates retain the direction and minimum magnitude of the trigger.

| Estimator | Mean absolute error | Within 5 m / 2,378 |
|---|---:|---:|
| Original motion difference | 40.08 m | 448 |
| Optical midpoint for 0–1.8 s extra age | 30.85 m | 205 |
| Earlier [first-alert network](FIRST_CALIBRATION.md) | 16.49 m | 475 |
| New neural median from optical history | 17.73 m | 439 |
| Combined Huber regression | **15.66 m** | **490** |
| Regression clipped to optical age range | 16.18 m | 436 |

Most of the improvement over the raw motion difference was already available from the earlier network. The Huber fit used 1,842 development first alerts. Its mean errors were 13.35 m for 876 forward triggers and 17.01 m for 1,502 backward triggers. The true 10–25 m stratum produced only 18 first alerts and none within 5 m under this correction.

## Changing the detector

We also tested 13 screens calibrated to limit alerts on unshifted controls and seven methods with additional protection against overstating a displacement. Each group has nine scenario triplets. Each triplet includes one control and equal shifts of both signs. Support requires a first declaration with verified association, correct sign, actual displacement exceeding 10 m and a quiet matched control. Within 5 m additionally requires accurate magnitude. A bounded result must also avoid every excessive lower estimate throughout the shifted history.

| Method | Control hits / 10,800 | Affected control groups / 1,200 | Supported / 21,600 | Within 5 m | Bounded |
|---|---:|---:|---:|---:|---:|
| Original two-fix rule | 242 | 98 | 4,095 | 782 | 3,975 |
| Extended two-fix rule | 2 | 1 | 2,372 | 448 | 2,355 |
| Adjacent motion and camera classifier | 20 | 14 | 2,318 | 1,091 | — |
| Multiple projected bearings | 30 | 17 | 4,350 | 247 | — |
| Neural outer quantile screen | 17 | 16 | 5,697 | 1,585 | — |
| Neural outer quantile with lower limit | 0 | 0 | 2,583 | 791 | 2,556 |
| Neural median with motion agreement and lower limit | 0 | 0 | 2,818 | 821 | 2,776 |

Zero observed control hits does not certify a safe limit. The two neural lower-limit methods overstated at least one limit in 17 and 27 of 1,200 groups respectively. The less conservative quantile screen recovered 4,373 forward shifts, a gain of 32.38 percentage points (SE 0.58) over the extended rule. It recovered 1,324 backward shifts, a loss of 1.59 points (SE 0.47). Hidden age naturally moves a reported aircraft backward along its path. The opposite direction is often easier to distinguish from delay alone.

| Final imposed distance | Supported forward / 2,700 | Supported backward / 2,700 | Within 5 m, both signs / 5,400 |
|---|---:|---:|---:|
| 10–25 m | 95 | 6 | 1 |
| 25–45 m | 668 | 94 | 266 |
| 45–65 m | 1,535 | 245 | 712 |
| 65–120 m | 2,075 | 979 | 606 |

These are the quantile screen's results. A single reliable detection distance would misrepresent the direction dependence. For the same queue delay, exposing its age instead of hiding it raised forward support from 441 to 655 of 1,200 and reduced backward support from 176 to 60. In the separate [cancellation test](AGE_CANCEL.md) this screen recovered only nine of 1,200 simultaneous forward shifts, with two control hits.

**The learned screen failed to transfer safely.** On earlier broader-delay data with receiver-assisted association it flagged 777 of 10,800 controls, versus four for the separately fitted linear quantile allowance. This gap rules out using the new detector as a default. The two archives differ in more than the timing interface. The comparison cannot isolate a single cause. See [transfer screens](metrics/pulse/api_held.csv) and [transfer point estimates](metrics/pulse/api_amount_held.csv).

## What the estimators use

For each linked report, project its signed residual onto the apparent flight direction, centering at 250 ms nominal age. Carry up to seven earlier bearings forward by adding the reported displacement minus velocity integrated over the intervening comparison times. Reset on a new optical link, weak geometry, a gap outside 0.25–4.5 s or a substantial direction change. Downweight older projections and retain their scatter. These residuals share errors. The weights impose a preference for reliable geometry and short extrapolation.

For projected level L and speed v the simplified ambiguity range is [L, L + 1.8v]. The nearest endpoint to zero gives directional evidence only when this range excludes zero. Noise, velocity drift, changing direction and the actual age of an unlabelled snapshot can invalidate this approximation. The learned alternatives combine three history lengths with 24 quantities each. A 32-unit network predicts three residual quantiles over 24 epochs from 82,887 verified observations. A separate logistic regression learns sign credibility from 32,535 qualifying two- and four-observation windows. The Huber fit combines older motion features with the new projected features at the frozen trigger.

The first 24 development seeds fit the detectors. The last 24 calibrate on 336 clip-seed groups using a finite-sample 98th percentile. Control calibration uses each group's maximum control score. Excess calibration uses each group's worst overstatement across all releases and arms, treating unverified claims as having zero support. The fixed legacy trigger permits the point regression to use all development seeds. True onset, age, perturbation, verification and identities enter simulation or scoring only, never the inference features. The paired SEs use ten blocks of twelve complete held seeds. CSV differences for detection use the extended detector. Amount comparisons use its raw point. Both directions share the same controls.

## What happens when displacement grows slowly?

An additional 120 held seeds (860004–860123) cross three age patterns with three displacement profiles. Extra age stays zero, jumps, or ramps up over five seconds. The position shift starts at the same instant and either jumps or grows linearly over two or five seconds. The estimator sees only the released measurements. Scoring uses current displacement at each payload, including during the ramp. No parameters were refit.

| Displacement profile | Forward supported / 3,600 | Backward supported / 3,600 | Within 5 m / 7,200 |
|---|---:|---:|---:|
| Abrupt | 1,469 | 510 | 483 |
| Two-second ramp | 1,316 | 483 | 356 |
| Five-second ramp | 1,050 | 487 | 275 |

These counts use the neural outer quantile screen. The same nine control flags recur across all three profiles because each has identical zero-shift controls. On the hardest matched five-second age and shift ramps, just 13 of 1,200 forward histories and 49 of 1,200 backward histories were supported and measured within 5 m. See [all ramp results](metrics/pulse/api_ramp.csv).

At the 1,901 frozen extended triggers the Huber correction reduced mean absolute error from 37.06 to 18.58 m (gain 18.49 m, SE 1.59). Within 5 m increased from 291 to 350 (gain 3.10 percentage points, SE 1.43). Backward triggers accounted for the improvement. Forward-trigger mean error increased by 0.31 m (SE 0.50). See [paired first estimates](metrics/pulse/api_amount_ramp.csv).

## Local replay

Run `python -m airwatch.api_stream --demo -110`. The example returned a −30.46 m lower estimate and a −104.51 m Huber estimate at 8.64 s for the 8.2 s comparison. Runs at 0 and ±65 m stayed quiet. For a recording use `--events events.jsonl --id DEMO` with the [offline input format](TAG_STREAM.md), supplying either explicit `position_t` or `seen_pos` in seconds. Sample clocks and tokens are unnecessary. If no age exists, explicitly setting comparison time to snapshot time reproduces the snapshot assumption. A final tick should drain pending reports. Use short, independent histories.

Streaming and batch first crossings and all six estimates agreed within 0.00001 m on the first held seed (270 histories, three triggers). The Windows CPU check took 4.69 ms p95 across 2,852 observation calls, excluding image inference, rendering, association and input preparation.

## Reproduce

Use the local synthetic optical cache and new output paths. The optional transfer tests need [earlier archives](RELATIVE_CLOCK.md).

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.api_hidden_trials "$r/Cadence836" "$d/ApiHidden" --until $until
python -m airwatch.api_hidden_results "$d" "$d/api_hidden.csv" --panels api --train --model "$d/api_hidden.json"
python -m airwatch.api_amount "$d" "$d/api_amount_first.csv" --panels api --train --model "$d/api_amount.json"
python -m airwatch.api_hidden_results "$d" "$d/api_held.csv" --panels cancel small transfer dynamic
python -m airwatch.api_amount "$d" "$d/api_amount_held.csv" --panels cancel small transfer dynamic
python -m airwatch.api_ramp_trials "$r/Cadence836" "$d/ApiRamp" --until $until
python -m airwatch.api_hidden_results "$d" "$d/api_ramp.csv" --panels ramp
python -m airwatch.api_amount "$d" "$d/api_amount_ramp.csv" --panels ramp
python -m airwatch.api_stream_check "$d"
python -m unittest airwatch.test_api_hidden airwatch.test_api_amount
```

The nominal 2 Hz position source feeds a 1 Hz API with rounded position ages, 15% snapshot loss, repeats, out-of-order arrivals and latency spikes. Repeated payloads and superseded snapshots are dropped. Independent reported velocity drift is present throughout. The nine scenarios cover stable timing, hidden state lag, recovery, separate velocity time, hidden queue, disclosed queue, snapshot timing, a 2.5 s outage with doubled drift, and uncorrected camera yaw. Other panels use eight synthetic reference bearings. Extra delay spans 0.1–1.8 s. Shift onset varies by ±3 s around the timing change. Each of four distance bands receives equal weight.

The 48 development seeds on 14 clips and 120 held seeds on ten clips produced 18,144 and 32,400 histories of up to 16 simulated seconds. The archive ran 04:14:14–04:23:09 UTC on 27 December 2026 (8 min 55 s wall time, including overlapping work).

The 32,400 additional ramp histories used the ten held clips. This run spanned 04:19:14–04:25:43 UTC (6 min 29 s), overlapping the first archive. The two elapsed times cannot be added.
