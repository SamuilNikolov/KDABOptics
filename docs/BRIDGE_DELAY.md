# How often does an old report look like a backward displacement?

The [follow-up experiment](BRIDGE_REVIEW.md) compares later optical and reported-motion evidence at three deadlines.

**A conservative screen prevented most false confirmations by withholding many real shifts.** With synthetic extra delays up to 4.8 s, the motion network reduced backward confirmations on 10,800 unshifted controls from 1,403 to 2. Supported detections fell from 2,420 to 666. Delays beyond training still caused 245 false confirmations. These results do not establish the cause of any discrepancy.

[All decisions](metrics/pulse/bridge_delay.csv) · [Paired changes from earlier rule](metrics/pulse/bridge_delay_pairs.csv) · [Extreme versus matched timing](metrics/pulse/bridge_delay_transfer.csv) · [Amount estimates](metrics/pulse/bridge_delay_amounts.csv) · [Weights](metrics/pulse/bridge_delay.json)

## Reproduce a failure locally

```powershell
python -m airwatch.bridge_delay_stream --demo 0 --delay 4.8
python -m airwatch.bridge_delay_stream --demo -160 --delay 2.8
python -m airwatch.bridge_delay_stream --demo 0 --delay 6
python -m airwatch.bridge_delay_stream --demo 0 --delay 6 --method motion
```

The default combines the original interval with the smaller of two physical scores. The first example has no displacement. The old rule would have reported −194.15 m. The new screen withholds the estimate because its score of 4.57 s is below the 5.06 s threshold. The second accepts a genuine displacement at a comparison time of 8.2 s. In the third, latency alone defeats the physical screen. Try the fourth to change just the score. Use `--events file.jsonl --id ID` for [offline observations](API_HIDDEN.md).

The CLI emits one initial candidate per short episode, or `no_candidate`. A withheld backward result has `direction=unresolved` and `estimate_m=null`. Its candidate amount and prior interval remain available for diagnostics. Forward calls are unchanged. The replay deliberately keeps the physical score as the default for interpretability. The learned alternative below is an exploratory comparison. No changes to the tower or live defaults.

## False confirmations versus missed detections

Each cell shows **false backward confirmations / supported detections**. Each count has a separate denominator of 10,800. The first two panels reuse the tests that motivated this experiment. The last two are new, paired timing tests.

| Guard | Uniform to 2.8 s | Mostly short, tail to 3.6 s | Balanced to 4.8 s | Extreme 4.8–6 s |
|---|---:|---:|---:|---:|
| Previous interval | 5 / 3,453 | 74 / 2,526 | 1,403 / 2,420 | 4,806 / 642 |
| Two distances | 0 / 747 | 0 / 453 | 6 / 577 | 2,243 / 152 |
| Logistic regression | 0 / 858 | 0 / 505 | 11 / 698 | 542 / 210 |
| Compact network | 0 / 1,111 | 0 / 685 | 18 / 865 | 1,020 / 247 |
| Motion network | 0 / 773 | 0 / 457 | 2 / 666 | 245 / 169 |
| Combined score | 0 / 1,096 | 0 / 745 | 3 / 891 | 2,497 / 237 |
| Upper quantile | 0 / 1,395 | 0 / 973 | 30 / 1,081 | 1,931 / 342 |

All added guards here use the one-per-thousand calibration target. On the balanced test the motion guard reduced false confirmations by 12.97 percentage points (paired SE 0.32) and reduced support by 16.24 points (0.48). The two false calls came from the gradual-change profile. Of 2,700 backward shifts in the 10–60 m bin, there were 13 verified resolutions and **zero** with a completely silent paired control.

The support condition is particularly demanding under long delays. On the balanced test the motion guard verified 1,229 shifts. Of these, 1,228 passed the paired check after screening. Only 666 had a control with no raw candidate. In the extreme test the motion guard increased the paired count from 961 to 1,850 by rejecting ambiguous controls, even while the stricter count fell from 642 to 169. The paired false rate rose 2.25 percentage points (SE 0.25) between the balanced and extreme tests.

A less conservative motion cutoff of five per thousand retained 1,072 supported results with no false confirmations on the mostly short panel. On the balanced panel it gave 40 false confirmations and 1,172 supported detections. On the extreme panel it gave 1,234 and 323. Choosing a cutoff requires evidence about timing in the intended deployment.

## Does training with older reports help the amount estimate?

Mean absolute error in metres on **identical** first backward candidates in each column follows. The point estimates here precede withholding.

| Estimate | Uniform | Mostly short | Balanced | Extreme |
|---|---:|---:|---:|---:|
| Candidates | 4,314 | 3,544 | 8,214 | 14,406 |
| Previous pooled time model | 25.55 | 33.55 | 68.53 | 143.32 |
| Motion network | 29.36 | 34.87 | 57.80 | 94.40 |
| New time model | 56.50 | 66.44 | 39.95 | 82.29 |
| Huber regression | 66.39 | 77.24 | 43.63 | 77.09 |

The new time model improved balanced error by 28.58 m (SE 0.98), but lost 30.96 m (0.76) under uniform timing. On the balanced test it produced only 240 supported results within 5 m versus 381 previously. Many additional triggers under severe delay are incorrect or early. Predicting a smaller displacement can improve overall error without improving the precise localization of genuinely shifted aircraft.

## What the comparisons mean

All methods inherit the [same first candidate](BRIDGE_RANGE.md). A prior forward call ends the episode. The new screen can withhold a backward candidate. It cannot pick a later, easier observation. The replay keeps the previous pooled amount for direct comparison. The [amount benchmark](metrics/pulse/bridge_delay_amounts.csv) separately evaluates alternative estimates on every first backward candidate, including incorrect calls.

Each test panel has **10,800 histories per arm**. An arm is an unshifted control, an initially forward shift or an initially backward shift. Within each matched triple, velocity errors, optical input, dropouts and reporting conditions are shared. Only the position shift changes. An optical match may change when the position is shifted.

* A **raw control** has a first candidate in either direction. A **control** in the main results is specifically a resolved backward decision on an unshifted aircraft.
* **Wrong** counts all backward resolutions that lack a verified match or a current shift below −10 m, across all three arms. This includes calls before the discrepancy starts.
* **Verified** counts correct resolutions on the initially backward arm. **Paired** also requires no resolved backward call in the corresponding control. **Supported** imposes a stricter condition. The control must have been completely silent even before withholding. **Precise** further requires a point below −10 m and within 5 m of truth. Every miss remains in the denominator.
* Mean absolute error on the decisions table is conditional on resolution. The amount table holds the evaluation set fixed. Comparing errors only on the easiest retained cases can overstate the improvement.

### How delay is handled

We subtract a 10 m deadband from two observed distances behind the expected track, then divide each by reported speed. One distance uses transported optical evidence. The other uses the accumulated discrepancy between reported motion and the positions implied by successive velocities. The smaller of these two values is the `both` score. Its unit is seconds. It measures how much lateness could explain the observation, with optical and motion error still present.

The other scores are the individual distances normalized by speed, a logistic regression, two neural classifiers trained jointly with a conditional amount estimate, a combination of the two-distance score and log-transformed neural evidence, and the negative upper quantile of an elapsed-time estimate. The compact network sees the [optical transport features](../airwatch/api_transport.py). The motion network adds velocity, chord and geometry contrasts. No method receives the actual hidden delay, clip name, aircraft type, absolute position, onset or event time as a predictor.

For each score we rank unshifted histories on a separate calibration set. Missing and forward first calls have score minus infinity. The cutoff is rank `ceil((n + 1) × (1 − α))` with strict exceedance. We test 0.1% and 0.5% per history, plus 1% and 5% on the maximum over nine conditions for the same timing seed and clip. These are **calibration targets**, with no guarantee on new timing or aircraft. The fitted data contain 8,623 first backward candidates. Of the 8,064 calibration controls, 1,802 had a first backward candidate.

Each of these 32 rules is evaluated alone and combined with the previous interval rule (suffix `_guard`). We also evaluate four fixed cutoffs for the two-distance test, the original interval and three variants that increase its upper end by the extra time allowance times speed. All 72 comparisons are reported. The CLI always requires both a passing score and an original upper interval endpoint below −10 m.

### Timing and uncertainty

Training uses 80 timing seeds starting at 874000. Calibration uses 64 starting at 875008. Both use 14 training clips. The two new tests share 120 seeds starting at 876000 across ten other clips, with DA62 and A320neo excluded from training. The 10–210 m shifts use four equal-width bins. Within each 16-seed cycle every clip covers all 16 size and delay combinations once. The delay bins are 0.1–1.2, 1.2–2.8, 2.8–3.6 and 3.6–4.8 s. The extreme check maps each percentile into the corresponding quarter of 4.8–6 s. The normal case is unchanged. The other eight profiles vary the timing of the age change relative to the position change, backlog shape and outages. The drawn delay controls the profile and can differ from the delay on an individual fix.

The [earlier timing panels](BRIDGE_RANGE.md) check transfer to uniform 0.1–2.8 s and mostly short delays with a 5% long tail. None of the four distributions is a measured airport latency distribution. Standard errors use ten blocks of twelve seeds with matched clips, conditions and arms intact. They describe timing variation for fixed synthetic clips and fixed trained models. Zero observed errors do not prove zero risk.

## Reproduction and timing

Use the local cache and previous timing archives described in [the range study](BRIDGE_RANGE.md). Use fresh names for outputs. The streaming check reads the published weights.

```powershell
$r = "Results/Recognition/weather"
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
foreach ($split in 'fit','cal','held','extreme') {
    python -m airwatch.bridge_delay_trials "$r/Cadence836" "$d" $split --until $until
}
python -m airwatch.bridge_delay "$d" "$d/bridge_delay.json"
python -m airwatch.bridge_delay_results "$d" "$d/bridge_delay.csv" "$d/bridge_delay_pairs.csv" "$d/bridge_delay_amounts.csv" "$d/bridge_delay_transfer.csv" --model "$d/bridge_delay.json"
python -m airwatch.bridge_delay_check "$d"
python -m unittest airwatch.test_bridge_delay
```

On 27 December 2026 UTC, generation overlapped. Training ran 05:25:50–05:31:33, calibration 05:26:00–05:30:39, balanced testing 05:26:10–05:32:04 and extreme testing 05:30:39–05:36:00. The four runs generated 30,240, 24,192, 32,400 and 32,400 histories respectively. Each simulates at most 16 seconds. Fitting ran 05:31:33–05:31:44 and the aggregate comparison took about 31 seconds.

Sequential playback of the first four timing seeds on each new test covered 2,160 histories. It matched 940 first calls, including 760 backward candidates, cycling through the score and budget combinations. The maximum absolute numerical difference was below 0.00001. With 8,838 and 6,724 input calls, CPU p95 processing times were 2.15 and 2.35 ms respectively under concurrent load. These exclude rendering, recognition, matching and I/O.
