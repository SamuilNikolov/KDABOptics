# When did a report change, and by how much?

The camera sees an angle. A sequence of position reports supplies a trajectory. They answer different questions. This development experiment measures how much a short trajectory fit can add to the [optical discrepancy monitor](INTEGRITY.md) when the reported position changes abruptly. No radio data are generated or sent.

**Keep the estimates separate.** A 150 m jump along the line of sight can put the report far from its earlier trajectory while leaving the bearing unchanged. A well timed trajectory estimate can quantify that jump if physical motion was smooth. It cannot establish a 150 m optical range error. A constant displacement already present at the start, gradual drift, a clock step, a change of receiver or a genuine maneuver all deserve separate checks. Neither method establishes the cause of a discrepancy.

## Streaming a signed jump estimate

The [local step adapter](../airwatch/step_stream.py) reads the [mixed arrival protocol](INTEGRITY.md) from a file or standard input. It accepts a target ID, the nominal report rate and a gap budget in nominal report intervals. It uses the quadratic motion fit. Reproduce the following example with the [single-aircraft example folder](DISPLACEMENT.md), using a new events filename.

```powershell
python -m airwatch.delivery_replay $example --profile prompt --seed 0 --output step-events.jsonl
python -m airwatch.step_stream --events step-events.jsonl --id S04 --hold-ms 250 --report-hz 5 --gap-budget 2.25
```

Use the actual report ID from your example if different. The adapter emits one JSON object per released exposure and lists the packets first considered at that exposure under `reports`. Inspect `health`, `link`, packet `eligibility` and standard error counters before interpreting silence. A final `no_exposure` row accounts for packets without a later frame. An epoch change clears the trajectory and camera histories. Unavailable fixes reset the scan. A competing or lost link can prevent optical support while a trajectory check remains possible.

- **When**. `decision_s` is the consumer time including the reorder delay. For each detected local maximum, the estimated change lies in `(peak.last_before_s, peak.first_after_s]`. This is a fitted bracket, with no guarantee that it covers the actual change. A simulated flush at end of input is tagged.
- **How much**. `peak.east_m`, `north_m` and `up_m` describe the fitted change in the reported trajectory relative to local smooth motion. A reversal can produce another peak of opposite sign. These quantities are local ENU meters, including a local vertical component. A jump along the ray is not independent camera depth evidence.
- **Strength**. A raw peak can be explained by timing. Check `guarded` and `adjusted` separately. The latter adds the earlier scatter estimate where available. A null `prior_scale` means it used the original score. Scores are diagnostics, not calibrated probabilities.
- **Independent image evidence**. `peak.optical` contains the fitted change in rightward and upward residuals if available. `transverse_support` checks the optical change against the projected report jump. Separately, `bearing.time_guarded` checks sustained optical discrepancy. The camera bearing is independently derived but both tests use the same reports, so do not multiply their probabilities.

The experimental `peak.screened_transverse` field further checks whether the projected report change and optical change each clear four times their estimated noise. It limits the allowed disagreement using the projected change alone. This prevents a large radial jump from inflating the tolerance. Interpret it alongside `peak.adjusted`. The screen does not change the original indicators or historical results.

In one 16 s **synthetic A320neo squall departure** the reports shifted +25 m north and +10 m up at about 4 s, returning at 12 s. With prompt delivery the adapter found the onset and return at consumer times 4.86 s and 12.86 s. The first fitted report change was (0.00, +25.00, +10.00) m rounded to centimeters. Optical residuals changed by +25.46 m right and +10.64 m up. The first persistent optical response arrived at 5.26 s. This example changes smooth simulated position reports with no added position noise. The 3 m noise setting is a detector assumption. Use the repeated noisy studies below for accuracy.

| Simulated delivery | Reorder wait | Released reports out of 80 | Supported adjusted peaks | First persistent response after onset |
|---|---:|---:|---:|---:|
| Prompt | 250 ms | 80 | 2 | 1.26 s |
| Bursty | 250 ms | 71 | 2 | 1.26 s |
| Bursty | 500 ms | 79 | 2 | 1.50 s |
| Slow | 250 ms | 17 | 0 | None |
| Slow | 500 ms | 55 | 0 | 1.90 s |

These rows reuse one clip with seed zero. In the last row a persistent discrepancy survived even though neither transition produced a usable report jump. Keep both channels and allow the system to withhold an estimate.

## Recorded synthetic results by position report rate

The [rate comparison](metrics/cadence_836/summary.csv) uses **24 previously recorded synthetic camera tracks**, each replayed with 12 report noise realizations per rate. The image-only observations are fixed. The injected change lasts nine seconds. Counts include windows with no usable comparison. Delays describe only windows that alerted. All results in the table use the timing guard and the matching nominal rate.

| Reports/s | 25 m right or left | Median delay | p95 delay | 25 m with 15% loss | 10 m right or left | 10 m up or down | Drift 2 m/s |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 252/288 | 2.28 s | 7.22 s | 81/288 | 124/288 | 192/288 | 136/288 |
| 2 | 288/288 | 1.63 s | 4.98 s | 244/288 | 144/288 | 234/288 | 240/288 |
| 5 | 288/288 | 1.27 s | 4.78 s | 288/288 | 173/288 | 249/288 | 251/288 |
| 10 | 288/288 | 1.15 s | 4.17 s | 288/288 | 177/288 | 238/288 | 260/288 |

**Use 5 Hz as a starting point for these replay conditions.** Doubling the rate shortened the median 25 m response by about 0.12 s. It gave no additional 25 m lateral detections. Each rate used different jitter and noise draws, so small cross-rate differences cannot establish superiority. A 1 Hz feed with loss often had too little evidence to run the check at all (173/288 windows). Leaving the monitor at its 5 Hz default on a 1 or 2 Hz feed produced no usable 25 m lateral scores in either set of 288. Correct configuration matters before interpreting misses.

At 5 Hz, the camera detected 288/288 northward or southward 25 m shifts and 205/288 eastward or westward shifts. **A 150 m shift along the instantaneous line of sight triggered zero transverse alerts at all four rates.** The same was true for unaltered noisy reports and for a 200 ms timestamp discrepancy. This is a small control set with shared trajectories. It cannot establish a field false alarm rate or reliably identify the cause of a mismatch.

For 25 m lateral shifts at 5 Hz, the median late transverse vector error was **3.12 m**, p95 **5.93 m**. These are percentiles across 265 windows that had a late estimate, using the median within each window from five seconds after onset. All 288 windows produced an earlier or later alert. Detection and sustained measurement have different coverage. The unverified links in 12 of those windows were traced to the same heavy-rain DA62 departure frame at 15.133 s, while waiting for another packet. The evaluator could not assign a reference there. No displacement was measured on that frame. No known wrong links were counted in the rate study.

At 5 Hz the timing guard reduced 10 m lateral responses from 244 to 173 of 288 windows. A shift that could be explained by a timestamp error is harder to distinguish. In a separate four-second interruption, both silence and explicit invalid fixes produced gaps in 288/288 windows at 5 Hz. Both recovered a correctly linked position comparison in 287/288. Distinguish the two using the source health fields described in [the input protocol](INTEGRITY.md). Neither gap alone diagnoses jamming.

The [manifest](metrics/cadence_836/manifest.json) records source hashes and the table checksum. Run `python -m airwatch.check_cadence` without the camera recordings to verify the checksum, 26,208 windows, conditional counts and agreement across aircraft, weather and phase groups. To regenerate the table after the first campaign below, run `python -m airwatch.cadence_report "$r/Cadence836" --publish <new-directory>` with a new destination under an existing directory. The CSV contains the rate-matched and fixed 5 Hz settings. Use the `all` scope for totals.

## What the trajectory fit added

[Decision counts](metrics/steps_837/decisions.csv) · [Conditional accuracy](metrics/steps_837/accuracy.csv) · [Reproducibility record](metrics/steps_837/manifest.json)

**Use separate indicators for a report jump, a persistent optical disagreement and a change with both kinds of evidence.** In these development replays, the first two often caught different events. The table uses the quadratic fit at 5 Hz. Every row has 288 windows. “Either” means one or both indicators fired, even if their decisions occurred at different times. The final column has stricter requirements. It needs the first peak to match the first changed report, pass the timing guard and agree with a complete optical history linked to the correct aircraft.

| Injected change | Persistent optical | Guarded trajectory | Either | Verified transverse support |
|---|---:|---:|---:|---:|
| 10 m lateral | 173 | 242 | 270 | 190 |
| 25 m lateral | 288 | 288 | 288 | 194 |
| 10 m vertical | 249 | 235 | 284 | 193 |
| 25 m east or west | 205 | 285 | 286 | 168 |
| 25 m north or south | 288 | 288 | 288 | 200 |
| 150 m along sightline | 0 | 288 | 288 | 0 |
| 25 m lateral with packet loss | 288 | 58 | 288 | 45 |
| 2 m/s lateral drift | 251 | 0 | 251 | No abrupt step |

For the **25 m lateral change**, the median trajectory alarm arrived 0.65 s after onset. In paired windows it led the optical monitor by a median of 0.60 s. The 3D report jump estimate had a median vector error of 2.43 m and p95 of 4.25 m. It was within 5 m in 282/288 windows. The 194 supported transverse estimates had median error 1.98 m, with 191/288 windows both supported and within 5 m. Those two error distributions measure different quantities.

**Why did 94 windows lack direct optical support even though the optical monitor eventually alerted?** The trajectory fit needs usable observations for every packet around the jump. All 94 had at least one competing candidate during that short interval. In 78, the otherwise identical noisy control had no competition there. In 16, both versions had competition. A displaced report can make its own association ambiguous. The longer optical monitor could accumulate usable measurements later. Preserve that ambiguity when reporting identity. Reproduce the breakdown with `python -m airwatch.step_support "$r/Cadence836" "$r/Steps837"`.

For a **10 m vertical change** at 5 Hz the median absolute error in the up component was 0.98 m among 241 correctly timed first peaks before imposing the timing guard. After the guard, 232/288 windows had a correctly timed first peak and total vector error within 5 m. This measures an abrupt change in reported height. It does not establish absolute camera altitude accuracy.

For **150 m along the sightline**, the report fit had median 3D error 2.41 m at 5 Hz. It used continuity of reported motion. None of the 288 jumps was verified by the transverse camera measurement. A constant radial offset already present throughout the observation would have neither this discontinuity nor a bearing signature.

### Sensitivity to rate, motion model and time error

| Hz | Guarded 10 m lateral, linear | Guarded 10 m lateral, quadratic | Quadratic 25 m lateral, median 3D error after guard | Quadratic 25 m with loss, eligible |
|---:|---:|---:|---:|---:|
| 1 | 3/288 | 6/288 | 5.14 m | 58/288 |
| 2 | 43/288 | 45/288 | 3.58 m | 61/288 |
| 5 | 259/288 | 242/288 | 2.43 m | 58/288 |
| 10 | 288/288 | 288/288 | 1.58 m | 3/288 |

At 5 Hz the linear model caught more small steps in these mostly straight passes. The quadratic fit caught more 25 m lateral changes at 1 Hz (280 versus 254). At 10 Hz the time guard rejected all 250 raw quadratic responses to a 200 ms report delay. At 5 Hz it rejected all 148. Neither model gave a guarded response to the unshifted noisy control across these rates. Validate performance separately during genuine maneuvers, timing jitter and noise mismatch. These are paired analyses on the same data used for development.

Run `python -m airwatch.check_steps` to verify the 25,344 fits against the cadence tables using Python alone. To regenerate the archive from local jobs, add `--publish` and a new destination folder to the step report command below.

## Reproduction

Run from the project directory with the local replay recordings, optical results and the [recognition dependencies](../README.md). Use a future UTC deadline. Existing verified job blocks are reused. Publication requires a complete inventory and a new output directory. The two campaigns share a lock and run sequentially.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(3).ToString("o")
python -m airwatch.cadence_campaign "$r/Cadence836" --until $until --repeats 12
python -m airwatch.step_campaign "$r/Cadence836" "$r/Steps837" --until $until
python -m airwatch.step_report "$r/Cadence836" "$r/Steps837"
```

For a quick check of a single cached case, run `python -m airwatch.step_replay Results/Recognition/weather/Cadence836 WX_Heavy_departure_DA42 --hz 5`. It prints case, motion order, peak count, optical status, support, onset error in seconds and vector error in metres. A missing estimate prints `None`.

## Paired design

- Use 24 earlier **synthetic** camera tracks from near-runway departures and landings. Aircraft, orientation, phase, weather and trajectory are properties of these recordings. The 12 noise repeats reuse the same imagery. This is a development comparison with strong dependence between windows. No row represents a field trial.
- Replay 16 s at four nominal position rates. Per packet, add a random phase perturbation up to 0.065 reporting intervals around a phase of 0.22. These are irregular measurement timestamps with immediate delivery. They do not model network delay. Keep camera times unchanged. Only the baseline arm configured at the delivered rate enters the paired comparison.
- From 7 s, alter one aircraft's reported position. Test both signs of east and north 25 m, up 10 m, horizontal image-right 10 or 25 m, and 150 m along the instantaneous camera ray. A second image-right 25 m condition independently drops each packet with probability 0.15 throughout the clip. A drift grows at 2 m/s across the sightline. The delay condition substitutes positions from 200 ms earlier without changing the timestamps. It has a genuine position step from timing alone.
- Except in the ideal control, add Gaussian position noise of 3 m standard deviation per ENU axis with correlation 0.9 over 200 ms, scaled exponentially with interval. The unaltered noisy control, delay and spatial interventions share each block's noise and timestamps. Transform the changed local positions back to WGS84 before evaluation. Optical observations come from earlier image-only inference. The scorer uses actor labels and the injected changes after decisions.
- The step study excludes the separate four-second silence and invalid-fix conditions in the cadence study. Each of the 1,152 blocks contains 11 conditions fitted twice, giving 25,344 fits of 12,672 report windows. Comparing the fits does not double the evidence.

## Estimators

For each ENU coordinate fit a common linear or quadratic curve in time plus a step at a candidate packet. Use generalized least squares with the assumed noise covariance and an additional 0.25 m independent noise floor. The step coefficient is a signed vector in metres. Divide its norm by the modeled coefficient standard deviation, increased when residual scatter exceeds the assumed noise. Retain local peaks at or above 5. This scan threshold has no field probability interpretation.

| Nominal reports/s | Before candidate | From candidate | Next report to confirm |
|---:|---:|---:|---:|
| 1 | 4 | 3 | 1 |
| 2 | 4 | 3 | 1 |
| 5 | 6 | 3 | 1 |
| 10 | 12 | 6 | 1 |

A peak requires a score on either side. A gap over 1.5 nominal intervals resets the fit. The detector receives no change time. Detection latency includes the packet confirming the peak and the wait to the next camera frame. For a time-guarded alert, remove the part of the jump that a time shift of up to ±250 ms along the fitted velocity could explain and require the remaining score to reach 5. This guard can absorb a genuine spatial step parallel to motion.

For visual comparison, use the same weights on the signed report residuals perpendicular to each optical ray. Require the same linked, uncontested image track across the fit. Support needs a transverse score of at least 4 and vector agreement within the larger of three modeled standard deviations and 35% of jump magnitude. Angular noise is modeled as 0.02°. Both statistics contain the same report noise, so agreement is **not independent evidence from two position sensors**. The camera independently measures the bearing. Only a complete history of consistent frontal span estimates provides a separate experimental range-change diagnostic.

## Reading the audit

`decisions.csv` retains all windows in each group. Scopes overlap, so use `all` for totals. Positive and negative denote repeat parity, which sets displacement sign for spatial interventions only.

- `eligible` counts windows with enough uninterrupted data to test the first delivered packet at or after 7 s. A missed opportunity remains in the denominator. `pre` counts windows with any earlier peak. `peak` and `guarded` count windows with any post-change decision, including off-time peaks. `guarded_aligned` checks the first guarded decision's inferred onset against the exact first changed packet.
- `baseline` counts time-guarded optical discrepancy responses on correctly linked observations. `both`, `baseline_only`, `guarded_only` and `neither` partition the windows. `either` measures the diagnostic union. A positive `paired_gain_s` means the guarded trajectory response arrived earlier in a window with both decisions. No visual attribution follows from that union.
- `aligned` scores the first raw peak after the intervention, even when the time guard rejects it. `verified_support` additionally requires the guard, transverse support and the correct actor throughout the fit. `within_5m` counts aligned first peaks passing the time guard with 3D report-vector error at most 5 m. `optical_within_5m` instead requires verified support and at most 5 m two-component transverse error. Neither measure credits abstentions. Alignment and localization fields are blank for ideal, noisy and drift controls.
- `accuracy.csv` measures errors conditional on correct timing of the first raw peak. Always read sample counts alongside the decision table. Bias uses estimate minus injected shift. Horizontal and vertical errors are ENU quantities. The visual plane has its own local up direction. `inside_nominal_95` compares vector error to 2.79548 times the modeled scale, the 95% radius for three independent standard normal components. Selection at a peak, correlated windows, the noise floor and the scatter guard can change coverage. This checks a reference model, without certifying a confidence bound.

## How packet loss limits the step test

Run `python -m airwatch.step_availability Results/Recognition/weather/Cadence836`. For each frozen schedule, find the first delivered changed report and test whether a complete fit and both neighboring fits would be possible. This calculation uses timestamps alone. It gives an **upper bound on correctly timed decisions** for the 15% packet-loss arm, before any threshold, tracking or geometry checks.

| Reports/s | Current gap limit of 1.5 intervals | Allow 2.25 intervals | Allow 3.25 intervals |
|---:|---:|---:|---:|
| 1 | 58/288 | 234/288 | 263/288 |
| 2 | 61/288 | 240/288 | 282/288 |
| 5 | 58/288 | 223/288 | 273/288 |
| 10 | 3/288 | 175/288 | 260/288 |

At 10 Hz the fit and its neighbors need 20 packets in sequence. A single lost packet inside that sequence interrupts the current scan. More frequent reports can therefore reduce exact-onset eligibility even when the optical average remains usable. The relaxed columns describe hypothetical schedules. Crossing a long gap changes timing uncertainty and can invalidate identity or smooth-motion assumptions. Any relaxed estimator needs control runs with gaps and genuine maneuvers before interpreting its extra responses.

## Evaluating relaxed gap limits

After the two earlier studies complete, use the same source folders and a fresh UTC deadline.

```powershell
$until = (Get-Date).ToUniversalTime().AddHours(3).ToString("o")
python -m airwatch.gap_campaign "$r/Cadence836" "$r/Steps837" "$r/Gaps838" --until $until
python -m airwatch.gap_report "$r/Cadence836" "$r/Steps837" "$r/Gaps838"
python -m airwatch.circuit_campaign "$r/Circuits839" --until $until --repeats 10
python -m airwatch.circuit_report "$r/Circuits839"
```

The gap study applies **the same loss mask** to noisy, delay, lateral 25 m, vertical 10 m and radial 150 m conditions. The strict lateral replay must reproduce the earlier peak counts, eligibility, first guarded decision time and alignment. At 1 Hz cap the largest allowed interval at 2.25 s. At other rates test 1.5, 2.25 and 3.25 nominal report intervals. Each fit uses the delivered packet times with no interpolated positions. An explicit invalid fix always clears the fit. A new optical lock, ambiguous association or long gap prevents camera support even when a trajectory estimate remains possible.

Score the **first guarded alarm** after the intervention. Its time bracket runs from the last report before the fitted jump, exclusive, to the first report after the jump, inclusive. An alarm is aligned only if the bracket contains the true intervention time. Extra opportunities can also introduce an earlier incorrect alarm, so compare both gains and losses relative to strict scanning. The noisy control has no step. A delayed report has a real spatial discrepancy attributable to timing in this simulation. Report the number of alerts in both controls, regardless of timing. Keep errors conditional on bracket coverage separate from the fraction of all trials with a correctly bracketed estimate within 5 m.

### Results with missing reports

[Sparse replay table](metrics/gaps_838/summary.csv) · [Manifest](metrics/gaps_838/manifest.json)

Each row covers the same **288 simulated 25 m lateral changes per rate** under 15% random loss, fitted with a quadratic trajectory. The gap budget is the maximum number of nominal reporting intervals permitted between two delivered packets. “Aligned” requires a time-guarded trajectory alert whose first estimated onset bracket contains the injected change. The last three counts are subsets of aligned windows, with separate checks for estimation error and camera support.

| Hz | Budget | Eligible | Aligned | ENU error ≤5 m | Verified optical support | Supported beyond persistent optical alerts |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 2.25 | 234 | 195 | 95 | 19 | 1 |
| 2 | 3.25 | 282 | 268 | 189 | 57 | 2 |
| 5 | 1.50 | 58 | 58 | 56 | 45 | 0 |
| 5 | 2.25 | 223 | 223 | 209 | 156 | 0 |
| 5 | 3.25 | 273 | 273 | 252 | 190 | 0 |
| 10 | 1.50 | 3 | 3 | 3 | 1 | 0 |
| 10 | 2.25 | 175 | 175 | 175 | 115 | 0 |
| 10 | 3.25 | 260 | 260 | 259 | 169 | 0 |

Allowing two skipped reports restored many estimates at 5 and 10 Hz. At 5 Hz the median decision delay was 0.68 s and median vector error was 2.55 m among the 273 aligned estimates. At 10 Hz those values were 0.75 s and 1.73 m among 260. The persistent camera monitor already detected all 288 shifts at both rates. The additional benefit here is estimating **when and by how much the reported trajectory changed**. At 1 Hz, 122 aligned trajectory responses occurred when the persistent camera alert was absent, but just one had complete supporting visual evidence.

With the widest budget, a 10 m vertical step gave 175 aligned estimates at 5 Hz and 255 at 10 Hz, with verified optical support in 149 and 215 respectively. The 150 m radial step had **zero** such support at either rate. The 200 ms timing control produced 122 and 203 raw responses respectively, all suppressed by the guard. No raw quadratic alerts appeared in the matched noisy control at either rate. These short repeated clips cannot bound rare false alarms under different motion or noise.

Run `python -m airwatch.check_gaps` to audit 31,680 fitted windows, the timestamp eligibility counts, paired changes, file checksums and overlap with the preceding strict replay. Regenerate the archive with `--publish <new-directory>` on the gap report command above.

## Full-circuit controls

The circuit study uses **analytical report trajectories without images**. It measures how often the report continuity test reacts to a maneuver, noise or a time error. It cannot measure the optical monitor's false alarm rate. Each trial runs from lineup through taxi back to the starting point, with 12 s of unscored history. Across the five aircraft one repeat covers 3,720 s per condition and rate. Count decision times inside the scored interval. Normalize by elapsed time, including gaps, and inspect tested opportunities and circuits with alerts. Multiple peaks can belong to one disturbance. Overlapping detector settings and shared trajectories must not be pooled as independent hours.

| Control | Change relative to the baseline measurement process |
|---|---|
| matched | 3 m standard deviation per axis with correlation 0.9 at 200 ms |
| missing | Omit 15% of reports at random |
| clock_step | Use positions from 200 ms earlier during the second half of every minute |
| time_jitter | Perturb measurement time by Gaussian noise with 40 ms standard deviation, clipped to ±120 ms |
| short_memory | Reduce correlation at 200 ms to 0.4 |
| larger_noise | Raise position noise to 6 m per axis |
| invalid_fix | Mark position unavailable for four seconds beginning 30 s into each minute |

Alongside the raw and time-guarded scores, test a conservative noise adjustment. For each triple of timestamps, subtract the middle position from the linear interpolation of the two neighbors. Normalize the length of this residual by its modeled per-axis standard deviation times 1.53817, the median length of a three-component standard normal vector. Take the median of up to the last 12 nominal seconds or 30 triples, whichever is larger. Exclude **all packets** in the three fits used to select the current peak. A gap over 2.25 reporting intervals or an invalid fix clears the scale estimate. With fewer than 12 earlier triples, keep the original score. Otherwise clip the scale to [1, 4] and use the larger of that scale and the fit's existing scatter adjustment.

This adjustment can only suppress alerts. Real acceleration can increase the inferred scale. A reduction in control responses is useful only if measured alongside sensitivity to known discrepancies on separate positive trials. Phase counts identify the fitted onset phase of time-guarded peaks. They are counts, without normalization by phase duration.

### Results over complete analytical circuits

[Control counts and rates](metrics/circuits_839/summary.csv) · [Manifest](metrics/circuits_839/manifest.json) · [Sensitivity study](PHASE_SENSITIVITY.md)

At **5 Hz**, the quadratic model with a gap budget of 2.25 intervals produced the following local peak counts. Each row covers 50 simulated circuits, **10.33 hours** of elapsed simulation per condition, including time when no fit was possible. All conditions share the five underlying trajectories and use ten coupled noise repeats.

| Control | Tested peak locations | Raw | Timing guard | Guard and earlier noise adjustment |
|---|---:|---:|---:|---:|
| Matched | 186,000 | 0 | 0 | 0 |
| Missing reports | 125,344 | 0 | 0 | 0 |
| Invalid fix | 167,400 | 0 | 0 | 0 |
| Clock step | 186,000 | 440 | 0 | 0 |
| Time jitter | 186,000 | 908 | 1 | 0 |
| Larger noise | 186,000 | 293 | 87 | 1 |
| Short memory | 186,000 | 359 | 73 | 0 |

The timing guard alone left **8.42 peaks/hour** when the position standard deviation doubled. Adding the earlier noise estimate reduced that to **0.097/hour**. This is one surviving event under a specific simulated error model. With 15% random packet loss, prior calibration was available at 90,622 of 125,344 tested locations. Widening the budget to 3.25 raised the number tested to 152,669 without increasing the number calibrated. Extra coverage can mean more decisions without the adjustment.

At **10 Hz**, there was one adjusted peak in the matched control. The same DA42 repeat (seed 6) also alerted at the same time, 194.217 s, in the clock-step and invalid-fix conditions. A wider 3.25-interval scan of the missing-report version alerted at 194.319 s without prior calibration. The shared episode illustrates why adding up counts or hours across settings would overstate the evidence. No setting has established a field false alarm rate.

Use `python -m airwatch.check_circuits` to verify the 7,700 detector rows, elapsed time, rate normalization, nested gap counts and phase and aircraft totals. These rows come from 1,400 trials shared across multiple detector settings. The report command accepts `--publish <new-directory>` to regenerate the archive.
