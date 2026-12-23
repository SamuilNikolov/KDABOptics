# When did a report change, and by how much?

The camera sees an angle. A sequence of position reports supplies a trajectory. They answer different questions. This development experiment measures how much a short trajectory fit can add to the [optical discrepancy monitor](INTEGRITY.md) when the reported position changes abruptly. No radio data are generated or sent.

**Keep the estimates separate.** A 150 m jump along the line of sight can put the report far from its earlier trajectory while leaving the bearing unchanged. A well timed trajectory estimate can quantify that jump if physical motion was smooth. It cannot establish a 150 m optical range error. A constant displacement already present at the start, gradual drift, a clock step, a change of receiver or a genuine maneuver all deserve separate checks. Neither method establishes the cause of a discrepancy.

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
