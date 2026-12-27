# Can a camera tell a backward shift from a late position?

The [first-alert size study](BRIDGE_SIZE.md) keeps the decision fixed and tests how accurately its displacement can be estimated when the range of shifts changes.

**A 70 m shift at 70 m/s can look exactly like one extra second of hidden age.** A perfect camera can see where the aircraft is. It cannot tell which earlier point the transmitter sampled. In the straight-track experiment below, 1,360 of 2,160 shifted inputs are also possible without displacement. At a 1% false alert budget, even an ideal rule can catch at most **38.04%** under that experiment's assumptions.

This study follows the [temporary-delay tests](TRANSIENT.md). It evaluates first candidates offline. A mismatch does not determine the cause of the discrepancy. No tower or live warning default changed.

[Matched results](metrics/pulse/backward.csv) · [Paired changes](metrics/pulse/backward_paired.csv) · [Transfer](metrics/pulse/backward_transfer.csv) · [Ambiguity audit](metrics/pulse/backward_overlap.csv) · [Weights and thresholds](metrics/pulse/backward_model.json)

## Reproduce the tradeoff in a few seconds

```powershell
python -m airwatch.backward_stream --demo -110 --budget standard
python -m airwatch.backward_stream --demo 0 --delay 2.5 --budget standard
python -m airwatch.backward_stream --demo -110 --budget expanded
python -m airwatch.backward_stream --demo 0 --delay 2.5 --budget expanded
```

Both budgets receive the same 1 Hz API and optical evidence for each demo scenario. The first standard replay sees a −110 m shift and 0.8 s of extra lag, then estimates −110.10 m at the 8.2 s comparison. The second sees **no shift**, yet estimates −118.42 m because a 2.5 s increase in age exceeds the standard training envelope. The expanded replay stays silent in both cases. Neither silence nor a point estimate is conclusive.

Use `--events file.jsonl --id ID` or `--events - --id ID` for [local API and camera episodes](API_HIDDEN.md). The default experimental budget is expanded. The reported age-only span adds between zero and the assumed extra seconds of motion to the camera residual. It omits other errors. It is not a calibrated interval. The method consumes up to eight linked comparisons and stops at the first decision.

## Where the ambiguity comes from

Assume a constant speed v, a backward change of D metres and a simultaneous persistent latency change A. The image-to-report gap grows by **D + vA**. The two histories (D, A) and (0, A + D/v) give identical reports, bearings and velocities, even with a perfect camera and known onset. Additional images cannot label the age of the report.

If A is uniform on an interval of width W and independent of shared nuisance errors, the hypotheses overlap on a fraction max(0, 1 − D/(vW)) of the age interval. On that overlap the input distributions are identical. A detector can accept all the non-overlap and at most its false alert budget α from the overlap. Thus the true alert fraction is at most **min(1, D/(vW) + α)**. This also applies to the matching grid used here for integer-bin shifts. It is a scenario-specific ceiling. Timing priors, changes in velocity, independent measurement timestamps or distinct change times can alter it.

The [straight-track audit](../airwatch/backward_overlap.py) uses 80 shared nuisance draws per speed, 16 linked comparisons at 1 Hz and 0.1 s age bins centered from 0.15 through 1.75 or 2.75 s. Simulated velocity drifts, timing jitter, optical bearing error and position noise are shared across each alternative. Each unique observable history runs once. The two hypotheses index exactly the same predictions wherever they coincide. There is no tracking or association error in this audit. The direction statistic counts a first negative decision at or after the common change.

| 70 m at 70 m/s | Extra age up to | Backward calls on controls | Correct negative calls | Ceiling at 1% false alerts |
|---|---:|---:|---:|---:|
| Physical bridge, 1.8 s budget | 1.8 s | 3/1,360 | 755/1,360 | 59.82% |
| Physical bridge, 1.8 s budget | 2.8 s | 755/2,160 | 1,555/2,160 | 38.04% |
| Physical bridge, 2.8 s budget | 2.8 s | 7/2,160 | 769/2,160 | 38.04% |
| Motion network, standard | 2.8 s | 769/2,160 | 1,566/2,160 | 38.04% |
| Motion network, expanded | 2.8 s | 0/2,160 | 65/2,160 | 38.04% |

Rows that exceed the stated ceiling also exceed its 1% false alert budget. At the wider age limit the physical bridge with the correct budget achieves **35.60%** at **0.32%** false alerts. This favorable result is specific to a straight track under known timing limits.

## Camera-linked first alerts at KDAB

The most consequential choice was how much hidden age to allow. **Training with longer lags helped, but changing the alarm threshold mattered more.** The standard motion model produced 931 control alerts when the possible lag increased. With the same trained weights and a cutoff calibrated on both age limits, this fell to 74. Training on both as well reduced it to 36. Requiring the remaining physical gap to exceed 10 m brought the count to 13.

Each count below has a denominator of 10,800 histories. Controls count any first alert without a shift. A supported backward result needs a verified optical match, the correct direction beyond 10 m at the first alert and a quiet paired control. Only evaluation can check these conditions. Within 5 m also requires support. MAE uses only supported backward estimates, so the sample changes across rows.

| Test cap | Rule | Controls | Supported forward | Supported backward | Backward within 5 m | Backward MAE (m) |
|---|---|---:|---:|---:|---:|---:|
| 1.8 s | Previous two checks | 5 | 2,914 | 1,848 | 249 | 18.57 |
| 1.8 s | Standard logistic | 27 | 2,910 | 2,542 | 522 | 16.62 |
| 1.8 s | Standard motion | 63 | 2,908 | 2,239 | 438 | 17.25 |
| 1.8 s | Expanded constrained | 4 | 2,914 | 568 | 125 | 13.32 |
| 2.8 s | Previous two checks | 754 | 2,489 | 2,540 | 259 | 25.38 |
| 2.8 s | Standard motion | 931 | 2,470 | 2,764 | 380 | 23.54 |
| 2.8 s | Short training, wider cutoff | 74 | 2,588 | 908 | 142 | 25.63 |
| 2.8 s | Expanded motion | 36 | 2,587 | 1,085 | 179 | 18.93 |
| 2.8 s | Expanded constrained | 13 | 2,593 | 1,105 | 170 | 18.93 |
| 2.8 s | Expanded compact | 25 | 2,591 | 1,133 | 203 | 18.68 |
| 2.8 s | Expanded physical bridge | 25 | 2,592 | 1,593 | 96 | 37.86 |

On the shorter test the logistic rule gained 6.43 percentage points of support (paired SE 0.63) and 2.53 points within 5 m (0.23) versus the two-check rule. Control alerts rose 0.20 points (0.10). This operating point did poorly with longer lags, flagging 1,183 controls.

On the longer test the constrained model reduced control alerts by 6.86 points (SE 0.50) versus the two-check rule **at a cost of 13.29 points of backward support** (0.91). Compared with expanded motion alone, its control reduction was 0.21 points (0.05) and the support change was inconclusive at +0.19 points (0.32). Run it with `--budget expanded --constrain`. This uses the physical check and its own calibrated cutoff.

**Small displacements remain unresolved.** The expanded constrained rule supported 16/2,700 backward shifts in the 10–25 m band and 77/2,700 in the 25–45 m band. None of those estimates came within 5 m. In the 65–120 m band it supported 758/2,700 and got 163 within 5 m. For shifts shorter than one second of true travel at onset, it supported just 80/5,697. DA62 and A320neo support was 931/6,480 and 174/4,320 respectively. Speed, trajectory, viewpoint and weather all vary across these clips. Aircraft type alone cannot explain the gap.

## Methods and checks

All new rules use the previous signed two-check screen for forward alerts. Backward rules see only observed time differences, positions relative to the camera, reported velocities and measured bearings. Neither the scenario, true sample age, aircraft name, absolute clock, flight phase nor future comparisons enter the classifier. Ground truth is used for training and scoring. Only eligible linked rows with an apparent backward gap over 10 m enter the backward comparison.

* **Margin** deducts 10 m and the assumed age allowance times speed from the backward gap, then scales by optical uncertainty. **Bridge** takes the smaller of that score and the similarly adjusted change implied by integrated velocity. Its displacement estimate uses half the allowed age.
* **Linear** ranks by regularized logistic regression. **Compact** fits the 72 multi-lag optical and motion inputs from the previous study. **Motion** adds 30 rotation-invariant contrasts at lags 1, 3 and 7, including transverse acceleration, chord alignment, elapsed-time mismatch and changes in the optical residual. Two 32-unit tanh models each learn a backward logit and the magnitude conditional on a correct backward link. Training uses 24 epochs of binary log loss plus a smooth robust loss on positive amounts. The linear screen uses the motion model's estimate.
* **Confirm** needs two successive motion scores with the same link and at most 2.5 s between them. **Constrained** requires the physical margin to be positive as well. The CLI offers motion and constrained. The other rules are benchmark alternatives.

Training uses seeds 864000–864035 and 14 development clips of C172P, DA42 and B739 aircraft. The short fit uses 66,860 eligible rows including 23,755 positives. Mixed training adds the same trajectories with wider hidden ages, giving 138,481 rows including 47,358 positives. The expanded copies are correlated. Calibration uses seeds 864036–864071. Each clip-seed group contributes the highest negative control score in any of the nine histories. Standard calibration uses only 1.8 s draws. Expanded calibration also takes the maximum across the paired 2.8 s draws. The finite-sample 99th percentile gives a nominal 1% **backward** group target on 504 groups. Total false alerts also include an unchanged forward rule. The target need not hold under a distribution change.

The test uses disjoint timing seeds 865008–865127 and ten held DA62 and A320neo clips. Each seed-clip has the same positional error, onset, drift, losses, delays and camera draws for two levels of hidden age. A common uniform quantile selects 0.1–1.8 s or 0.1–2.8 s. Age can step up, start high, clear, ramp, wander, briefly spike, affect position separately from velocity, coincide with a 2.5 s outage and doubled drift, or split between state age and hidden queueing. For the queue, accepted reports may change. The primary and alternate folders swap age limits in four-seed blocks. The evaluator reconstructs **both** complete panels before scoring. Each panel has 10,800 controls, 10,800 forward and 10,800 backward shifts. The 16 s synthetic histories reuse the same imagery across seeds. This study estimates timing variability on these scenes.

Paired standard errors use ten blocks of twelve intact seeds. The paired file records additions and losses, including extended minus normal for each rule. The eight earlier holdouts in the transfer file use their own timing and shift distributions. Counts aggregate each control once. On the earlier API panel the standard motion network added 256 supported backward shifts and 157 within 5 m versus the two-check reference, at a cost of 111 more control alerts. The expanded version gave up 1,326 supported backward shifts and avoided ten control alerts.

## Reproduction

The demos run from the published weights. Full regeneration needs the [previous synthetic archives](TRANSIENT.md) and the Cadence836 clip cache. Use fresh filenames for generated models and tables. The three archive commands can overlap.

```powershell
$r = "Results/Recognition/weather"
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.backward_trials "$r/Cadence836" "$d/BackwardAge" --until $until
python -m airwatch.backward_extended "$r/Cadence836" "$d/BackwardExtended" --until $until
python -m airwatch.backward_alternate "$r/Cadence836" "$d/BackwardAlternate" --until $until
python -m airwatch.backward_results "$d" "$d/backward_transfer.csv" --model "$d/backward_model.json" --train --transfer
python -m airwatch.backward_results "$d" "$d/backward.csv" --paired "$d/backward_paired.csv" --model "$d/backward_model.json"
python -m airwatch.backward_overlap "$d/backward_overlap.csv" --model "$d/backward_model.json"
python -m airwatch.backward_stream_check "$d"
python -m unittest airwatch.test_backward
```

Wall times on 27 December 2026 were 04:42:30–04:55:03 UTC for the main archive (12 min 33 s), 04:44:15–04:50:13 for the paired training archive (5 min 58 s), and 04:46:21–04:53:46 for the alternate holdout (7 min 25 s). These jobs overlapped. The two development arms each generated 27,216 synthetic histories and the two test arms each generated 32,400. The straight-track audit separately used 6,720 unique 16-fix histories.

The sequential check used the first four held seeds of both archives, 2,160 histories per policy. Standard issued 458 candidates in 21,381 calls, expanded 230 in 22,243. First indices agreed with batch inference and the largest point difference was below 0.00001 m. CPU p95 per input was 2.09 and 2.12 ms respectively during concurrent jobs, excluding acquisition, rendering, image inference, association and I/O. A separate check of the expanded constrained replay issued 217 candidates in 22,298 calls with the same agreement and a p95 of 0.76 ms. These timings used different background loads and should not be compared as a speed ranking.
