# Does training on two velocity clocks help?

**The estimates became substantially more stable when the velocity timestamp changed. The absolute distance error remained large.** On 7,524 matched comparisons, the estimated displacement changed by an average of 14.82 m with ordinary pooled training and 3.84 m with the strongest penalty for disagreement. That same model still had 48.46 m mean absolute error on the fresher-velocity side of the comparison.

[Decision rates](metrics/pulse/clock_transfer.csv) · [Distance errors](metrics/pulse/clock_transfer_amount.csv) · [Paired decisions](metrics/pulse/clock_transfer_paired.csv) · [Cross-clock changes](metrics/pulse/clock_transfer_clocks.csv) · [Weights and cutoffs](metrics/pulse/clock_transfer.json)

## Local checks

```powershell
python -m airwatch.clock_transfer_stream --demo -160 --delay 2.8
python -m airwatch.clock_transfer_stream --demo -160 --delay 2.8 --method strong
python -m airwatch.clock_transfer_stream --demo 0 --delay 6 --method strong
```

The first replay withholds a genuine displacement despite an estimate of −156.30 m, close to the simulated −160 m. The stronger penalty accepts it and reports −166.79 m. The same model incorrectly accepts a stale unshifted report in the third example. Use `--events file.jsonl --id ID` for [short offline inputs](API_HIDDEN.md). A withheld result has a null estimate and retains the candidate for diagnostics. This first-candidate replay leaves forward decisions and live defaults unchanged.

## What changing only the velocity timing did

The first two columns show the mean absolute difference **between predictions** on matched releases. The final two show mean absolute error **against truth**, including all first backward candidates on the new panels. All values are in metres.

| Training | Shared vs fresher velocity | Partial vs switching lag | Partial MAE | Switching MAE |
|---|---:|---:|---:|---:|
| Previous model | 30.70 | 16.00 | 53.24 | 52.23 |
| Together | 37.15 | 20.69 | 55.50 | 54.60 |
| Separate | 11.76 | 6.89 | 49.94 | 49.85 |
| Alternate | 16.98 | 9.63 | 50.05 | 49.37 |
| Pooled | 14.82 | 8.98 | 50.55 | 49.20 |
| Paired | 7.14 | 4.24 | 49.57 | 49.16 |
| Strong | 3.84 | 2.35 | 47.90 | 47.74 |
| Compact | 11.32 | 6.78 | 48.65 | 47.72 |

The strongest penalty reduced sensitivity to the velocity clock by 10.98 m (paired SE 0.54) on shared versus fresher velocity and 6.63 m (0.21) across the 7,531 matched partial and switching comparisons. Its improvement over pooled training on actual error was smaller, 2.64 m (0.63) across 7,791 partial candidates and 1.46 m (0.52) across 7,842 switching candidates. Compact training was competitive on actual error despite being more sensitive to timing.

## Decisions and limitations

Every cell shows **false backward resolutions on controls / supported backward detections**. Each count has its own denominator of 10,800. All methods here use nominal calibration at a target of one per thousand.

| Training | Shared | Fresher | Partial | Switching | Extreme delay |
|---|---:|---:|---:|---:|---:|
| Previous | 3 / 560 | 7 / 568 | 3 / 657 | 3 / 613 | 157 / 140 |
| Pooled | 17 / 857 | 37 / 844 | 15 / 878 | 15 / 864 | 1,144 / 237 |
| Paired | 12 / 790 | 14 / 758 | 8 / 793 | 8 / 783 | 1,192 / 197 |
| Strong | 29 / 989 | 37 / 976 | 21 / 1,020 | 15 / 998 | 2,030 / 293 |
| Compact | 9 / 781 | 10 / 750 | 6 / 818 | 5 / 780 | 1,240 / 214 |

On the fresher-velocity panel, paired training reduced false resolutions relative to pooling by 0.21 percentage points (SE 0.08) while support fell 0.80 points (0.15). On the partial panel, strong training increased support by 1.31 points (0.17) relative to pooling. Only five of its 1,020 supported detections came from the 2,700 shifts in the 10–60 m band. Just one of the five was within 5 m.

The 4.8–6 s extreme-delay panel remains a failure case. The stricter calibration reduced false confirmations for strong training from 2,030 to 17, while support fell from 293 to 23. Training for stable estimates cannot determine whether a delay or a position error caused the observed mismatch.

## Training and timing design

All runs use the [same first backward candidates](BRIDGE_DELAY.md). A model cannot move a decision to a more convenient comparison time. The previous model is represented by its motion classifier and elapsed-time point estimate. Each new model uses the same 32-unit tanh architecture with two outputs, a backward classification logit and a correction in seconds. The corrected distance adds that correction times reported speed to the original optical and trajectory estimate. The error in metres is trained with a smooth robust loss on **all** candidates. Unverified cases receive a training target of zero. Classification requires a verified current backward discrepancy beyond 10 m.

* **Together** uses the original training histories in which position and velocity share the hidden processing delay.
* **Separate** resamples those histories with velocity on the nominal clock. Positions, shift direction, velocity bias and noise, cameras and schedules are retained.
* **Alternate** chooses one clock setting per clip and seed, preserving all conditions and arms together.
* **Pooled** includes both sets. Each fit receives 32 epochs, so the larger training set also gets more optimizer steps.
* **Paired** and **strong** use the same samples, initialization and training order as pooled. They additionally penalize differences between logits and between predicted metres on matched rows, with relative strengths 1 and 4. Matching requires the same trial and arm, original comparison time, relative reported position and optical exposure, verified on both sides. Earlier histories can still differ. Equal ground truth on each such pair is checked during fitting.
* **Compact** uses both sets and masks the additional velocity and motion contrasts. The remaining optical transport inputs still use velocity.

The 80 training seeds begin at 874000. The two previous timing sets with shared and separate velocity clocks use 120 test seeds beginning at 877008. The new partial and switching tests use the same 120 seeds beginning at 879000. Both retain the original position trajectory and reported velocity noise. In one, the velocity's extra lag is a fixed fraction of the position's extra lag, uniform from 10% to 90% per clip and seed. In the other, the velocity's timing mode reverses once at a random boundary from three seconds before to four seconds after the scenario transition. The models receive no mode, absolute time, event onset, clip, identity or paired key. Only the simulator uses the actual age.

Both new panels use 10–210 m shifts, 0.1–4.8 s extra delay draws, nine profiles and three arms per condition. Each panel has 10,800 controls, 10,800 initially forward histories and 10,800 initially backward histories. The test clips exclude the training aircraft types. The first eight seeds of the partial panel were used for a software check on a small training subset. These are exploratory tests with synthetic imagery, repeated clips and no measured distribution of receiver timing.

The decision rule first requires the [previous interval](BRIDGE_RANGE.md) to resolve backward. Score cutoffs are independently fitted on [two control panels](REVIEW_WATCH.md), with targets of one and five per thousand. Nominal uses delays up to 4.8 s. Worst takes the larger of this cutoff and the cutoff from the 4.8–6 s stress panel. Passing the score with a point at or above −10 m withholds the decision and increments `point_conflict`. These extra rules can reduce the actual number of issued calls. No target is guaranteed on another distribution.

The point table scores every first backward candidate before withholding. The decision table uses the [strict support definition](BRIDGE_DELAY.md), including a completely silent raw control. Error among resolved calls depends on selection. Matched point stability compares only common verified releases with identical positions, epochs and exposures. Paired control and support changes include **every history**, including those without a common trigger. Ten blocks of twelve timing seeds keep matched histories together. Standard errors exclude retraining, calibration variability and new sites.

## Reproduction

Start with the [control and paired clock archives](REVIEW_WATCH.md) and the [earlier training and test sets](BRIDGE_DELAY.md). Use fresh paths for generated files. The streaming verification uses the published weights.

```powershell
$r = "Results/Recognition/weather"
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
foreach ($split in 'fit','partial','switch') {
    python -m airwatch.clock_transfer_trials "$r/Cadence836" "$d" $split --until $until
}
python -m airwatch.clock_transfer "$d" "$d/clock_transfer.json"
python -m airwatch.clock_transfer_results "$d" "$d/clock_transfer.csv" "$d/clock_transfer_amount.csv" "$d/clock_transfer_paired.csv" "$d/clock_transfer_clocks.csv" --model "$d/clock_transfer.json"
python -m airwatch.clock_transfer_check "$d"
python -m unittest airwatch.test_clock_transfer
```

The together, separate and alternating fits used 8,623, 8,596 and 8,563 first backward candidates. The pooled, paired, strong and compact fits used 17,219. The two penalty fits aligned 7,927 pairs.

On 27 December 2026 UTC, generation started at 05:51:45 and finished at 05:57:39 for training, 05:57:56 for partial and 05:57:55 for switching. The three runs overlapped. Each history represents at most 16 simulated seconds. Fitting took 17 wall seconds and aggregate evaluation took 40 seconds.

Sequential replay used 1,080 histories on each new test. It reproduced 365 and 359 initial calls including 264 and 256 backward candidates respectively. Maximum numerical difference was below 0.00001. CPU p95 across 8,539 and 8,546 input calls was 1.34 and 1.33 ms under concurrent load. These measurements exclude rendering, image processing, association and I/O.
