# Does camera motion help correct an erroneous reported speed?

[Final 1 Hz velocity comparison](FORWARD_FINAL.md) · The extended run evaluates the frozen cautious method on a separate set of timing draws.

The [directional lower-limit study](DIRECTION_FLOOR.md) asks how much displacement can still be claimed after allowing for hidden age and velocity error.

A speed error can accumulate into an apparent position error while we wait for more 1 Hz updates. The [first revision study](REVISION.md) found that simply extending the fit made the estimate worse under a persistent speed error. This experiment tests whether the independently observed image trajectory helps separate the two.

[Variable displacement results](metrics/velocity/test.csv) · [Fixed sizes](metrics/velocity/fixed.csv)

## Results at 3.5 seconds after the first optical response

Counts below are for 1,080 shifted tests per row, plus 540 unshifted controls. The shift is uniformly distributed from 10 to 55 m and evaluated in both directions on identical histories. Every success must have a first response after onset, a verified camera link, correct initial and revised signs, absolute error at most 5 m and a silent paired control. Misses and abstentions count against success. The false column counts unshifted first responses. Refinement does not change the decision to respond.

| Condition | Raw | Optical | Combined | Agreement | False / 540 |
|---|---:|---:|---:|---:|---:|
| New API delay | 377 | 331 | 346 | 359 | 0 |
| Delay clears | 352 | 276 | 294 | 311 | 0 |
| Persistent ±2 m/s speed error | 69 | 196 | 262 | 202 | 1 |
| Speed error builds over two seconds | 271 | 319 | 321 | 300 | 1 |
| Three-second side receiver outage | 128 | 115 | 107 | 121 | 2 |
| Extra 150 ms RMS jitter | 163 | 153 | 139 | 155 | 4 |
| Both paths delayed | 70 | 53 | 113 | 84 | 134 |
| Position state 320 ms older | 96 | 80 | 150 | 127 | 55 |

With a persistent speed error, combining the two estimates gained **17.87 percentage points** over the raw revision (paired standard error 1.83 points). Among 388 eligible responses the median absolute error fell from 8.74 to 3.48 m. The fixed-size 25 m test also improved, from 10 to 43 accurate estimates out of 360. The 15 m test rose from zero to eight out of 360. Small shifts remain particularly difficult.

With a new delay but no imposed speed bias, combined refinement cost 2.87 points (SE 1.05). Even requiring agreement lost 18 accurate estimates. The shared-delay case still produced **134 false responses in 540 controls**. A more accurate metre estimate on a subset of histories cannot establish whether an alert was appropriate. Leave the default unchanged.

## How to read the methods

A camera-supported first response fixes the split. Every future revision consumes only observations delivered up to that horizon. The raw reference uses the [fixed-split fit](REVISION.md). The slope method adds a speed bias with a 2 m/s prior scale. The weak method uses a 1 m/s scale. Both fit an unknown position intercept and a jump.

The optical method propagates one pre-split position forward and backward using observed velocities. It measures the predicted path perpendicular to the delivered camera bearings at exposure time. Projected speed drift can then be estimated with allowances for anchor, velocity and image errors. Post-split positions are excluded from this speed estimate. The subsequent metre estimate still needs the report series.

Combined adds the optical and report scores before estimating the speed correction. Both reuse the same velocity samples, so this is a heuristic and its weights are not independent confidence measures. Agreement requires both corrections to point the same way and differ by less than 1 m/s, otherwise it uses a tighter 0.45 m/s report prior. All corrections are clipped to ±3 m/s.

The experiment reuses the ten synthetic A320neo and DA62 camera recordings with 54 independent timing seeds for each evaluation set. Size and shift timing are balanced in the fixed set. Development uses 27 other seeds and 14 different B739, DA42 and C172P recordings. The drift challenge reaches a randomly signed 1–3 m/s over two seconds starting at clip second 4–10. Results share camera footage. The paired standard error groups signs and clips by timing seed and does not estimate variation at a new real airport. The cases have known simulated causes. In particular, hidden state age and displacement can remain indistinguishable.

## Reproduction

Use the local Cadence836 cache and a new output directory. Keep the input histories local.

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Speed"
python -m airwatch.velocity_tapes "$r/Cadence836" $d
python -m airwatch.velocity_results $d --role test
python -m airwatch.velocity_results $d --role fixed
python -m unittest airwatch.test_velocity_fit
```

The follow-up in `airwatch.forward_run` evaluates six displacement sizes from 10 to 60 m across three onset offsets, 13 timing and velocity scenarios, both shift directions and an unshifted control. Each complete block contains 18 batches. It saves small, checksummed outcome arrays instead of the camera exposures and raw histories. Field names distinguish scores from post-hoc evaluation labels. Never supply link correctness, early flags, imposed timing, aircraft identity, control outcomes or simulated shift magnitude to an estimator.

Use `airwatch.forward_report.COLUMNS` to read the version-one layout. Its original manifest names both the camera speed estimate and the optical displacement `optical`. The reader calls the first one `optical_mps` and retains `optical` for metres. The report compares each method with raw estimates from the same horizon and computes paired standard errors across complete 18-batch blocks. Each block includes all six sizes and offsets. The exploratory blend weights the combined estimate more when estimated speed bias is high and the camera and report estimates agree.

```powershell
# Use a fresh folder and a UTC deadline within ten hours. Example for a short run.
$until = [DateTimeOffset]::UtcNow.AddMinutes(30).ToString("o")
python -m airwatch.forward_run "$r/Cadence836" "$r/ForwardStudy" --until $until --limit 54
python -m airwatch.forward_report "$r/ForwardStudy" "$r/Forward54.csv" --limit 54
python -m unittest airwatch.test_forward_report
```

Only report fully completed blocks. If the deadline arrives before 54 batches, select a smaller completed multiple of 18 with at least 36 batches. Create a file called `STOP` in the study folder to end a running study at the next internal check.

## When should the camera change the estimate?

Always applying a speed correction helps when velocity is wrong and can harm an already good estimate. We tested whether signed agreement and optical support can select the useful corrections. This changes only the displacement estimate after the initial response. It cannot prevent false responses.

[Exploratory results](metrics/velocity/exploration.csv) · [Separate timing replication](metrics/velocity/replication.csv) · [Fitted coefficients](metrics/velocity/gate.json)

The table uses the replication set at +3.5 s. Each row has 2,160 shifted trials and 1,080 controls. The columns count successes under the same strict rule as above. The last column gives the change from raw in percentage points and one paired standard error for the cautious policy. Six complete blocks provide only a rough estimate of uncertainty.

| Condition | Raw | Always combined | Select | Cautious | Cautious gain ± SE |
|---|---:|---:|---:|---:|---:|
| Persistent 1–3 m/s bias, either sign | 137 | 321 | 299 | 261 | +5.74 ± 0.60 |
| API delay begins | 520 | 424 | 505 | 516 | −0.19 ± 0.06 |
| API delay clears | 501 | 439 | 490 | 499 | −0.09 ± 0.06 |
| Persistent 0.25–1 m/s bias | 448 | 412 | 437 | 440 | −0.37 ± 0.29 |
| Bias grows over two seconds | 406 | 383 | 390 | 389 | −0.79 ± 0.45 |
| Both paths delayed | 150 | 176 | 155 | 147 | −0.14 ± 0.09 |
| Hidden position age | 168 | 184 | 167 | 166 | −0.09 ± 0.12 |

For the larger persistent bias, select recovered 162 of the 184 net extra successes from always combining. Its cost on a new API delay was 15 successes. Cautious lost four there and gained 124 under large bias. These are tradeoffs across separate simulated conditions. A deployment mix has yet to be measured. **The drift result did not replicate.** Select gained 1.48 points in exploration but lost 0.74 in replication. None of these policies addresses the 240/1,080 shared-delay or 232/1,080 hidden-age false responses. The reference remains raw.

### Training and evaluation boundaries

* We fit two regularized logistic models to verified responses on development recordings, using both decision time and +3.5 s. Histories can contribute multiple rows. The first 18 development seeds supplied 3,316 rows to the speed fault model, which distinguishes the persistent and growing speed errors from other development scenarios. The second fit uses 714 rows where only one estimate came within 5 m. It predicts which won. An early response has zero displacement as its training target.
* Select uses the combined estimate above a fault score of 0.5. Cautious raises the threshold to 0.70063, the empirical 97th percentile rounded up to an observed score across 158 active API onset or recovery histories on the remaining nine development seeds. Each history contributes its maximum across arms and horizons. This is a development heuristic with no guaranteed error rate.
* Soft uses the fault score as a continuous weight. Benefit uses the second model with a 0.5 cutoff. Shrink interpolates linearly from raw at a benefit score of 0.25 to combined at 0.75. All five require positive camera information and matching estimate signs. Their inputs exclude absolute time, aircraft, direction of shift, imposed conditions, link correctness and paired outcomes.
* We examined batches [0, 216) and fixed select and cautious as the main comparisons for [252, 360) before scoring that range. These are disjoint simulated timings on the same ten evaluation clips. The 36 omitted batches separate the two ranges. The CSVs include secondary methods, the first response, and a separate 25 m breakdown. A timing replication does not establish performance on new footage.

To reproduce with the local development cache and at least 360 complete forward batches, use new output filenames. Omit `--compact` for every individual size.

```powershell
python -m airwatch.speed_gate_train "$r/Speed" "$r/gate.json"
python -m airwatch.speed_gate_report "$r/ForwardStudy" "$r/exploration.csv" --model "$r/gate.json" --stop 216 --compact
python -m airwatch.speed_gate_report "$r/ForwardStudy" "$r/replication.csv" --model "$r/gate.json" --start 252 --stop 360 --compact
python -m unittest airwatch.test_speed_gate airwatch.test_forward_report
```
