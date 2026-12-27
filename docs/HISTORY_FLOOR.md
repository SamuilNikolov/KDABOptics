# Does a reported jump still describe the current position?

The [latest-ray comparison](ANCHOR.md) adds a direct check of the current payload to the history model.

**A displacement measured across a change can outlive the error itself.** If a +40 m error disappears, a motion detector can see a −40 m jump when the current error is zero. If +40 m becomes −40 m, it can see −80 m. The earlier experiments mainly held the spatial error constant after onset. We now check every accepted prefix against the **latest released payload**, including after recovery and reversal.

[Aggregate counts, thresholds and paired uncertainty](metrics/pulse/history.csv) · [Calibration and quantile models](metrics/pulse/history_floor.json) · [Earlier two-horizon test](DIRECTION_FLOOR.md)

## Persistent errors versus moving errors

Consider the rule that subtracts 750 ms of travel and a calibrated uncertainty allowance from the absolute camera-supported motion estimate. Keep its sign and require **more than 10 m** to remain. The table uses calibration on persistent spatial errors and a 2% development target for any positive overstatement. Each panel contains 1,200 clip and timing groups, nine timing or error patterns per group, and two shift directions plus a matched control per pattern.

| Test panel | Groups with an excessive claim above 10 m | Supported histories out of 21,600 | Supported share |
|---|---:|---:|---:|
| [Fixed sizes](REBOUND.md) | 13 | 3,454 | 15.99% |
| [Continuous sizes](RETURN.md) | 5 | 3,638 | 16.84% |
| [Repeated delays](CYCLE.md) | 33 | 3,480 | 16.11% |
| Changing spatial errors | 295 | 2,094 | 9.69% |

In the changing panel, **only two of 10,800 unshifted controls crossed 10 m**, yet 572 shifted histories contained an excessive claim. Of those, 248 made at least one statement whose direction or 10 m threshold was unsupported. Counting only false alarms on unshifted controls misses this failure.

The three-second error produced excessive claims in 140 groups and a sign reversal in 280. A single group can fail both. Allowing credit for any earlier displacement in the claimed direction still left 87 and 274 groups respectively with excessive claims. The ordinary step produced none. A five-second increase with no extra ageing earned just five supported histories out of 2,400. A rule tuned to abrupt changes misses gradual ones.

Recalibrating the same rule on moving errors reduced the 295 groups to three (−24.33 percentage points, paired SE 1.65). Supported histories fell from 2,094 to 308 (−8.27 points, SE 0.28). The fitted allowance increased from 1.93 to 11.40 model standard errors in addition to the travel budget. This is mostly abstention. We left the default monitor unchanged.

The nominal target applies to **all positive limits**, including those at or below 10 m. Without the 10 m reporting threshold, fixed calibration exceeded current truth in 34, 24, 105 and 364 groups respectively across the table. The last figure fell to four with dynamic calibration. These are empirical tests on synthetic data. They do not guarantee field coverage.

## Alternatives

The camera quantile model with fixed calibration supported 4,443 histories on the continuous panel (+3.73 points versus the 750 ms rule, SE 0.23). It also overstated 15 groups versus five. Under recurrent delays it supported 4,623 histories but overstated 91 groups. The more conservative 1.05 s travel budget reduced those 91 groups to 12, retaining 2,750 supported histories. No tested history rule maintained both high sensitivity and low overstatement across these panels.

All rules start with eligible [camera-linked prefix fits](REBOUND.md). The standard-error rule subtracts an uncertainty multiple alone. The time-budget rules subtract a fixed travel allowance first. Mixed uses the estimate that allows a sustained clock change. Agree requires the plain and mixed optical checks, matching signs and uses the smaller magnitude. Motion and camera regressions fit a smoothed 90th percentile of normalized overstatement on the first 36 development seeds with ridge regularization. Both use the plain estimate. Camera adds the optical residual features. The predictions set an initial allowance before the independent threshold calibration.

## Scoring every prefix

1. Compute directional credit from the actual along-track shift at the **source pulse of this payload**. Early, unverified, wrong-direction and unshifted observations get zero credit. Only the scoring code sees this information. A delivered position can already be old. This test does not certify the aircraft's position at wall-clock display time.
2. For each clip and timing draw, find the largest standardized excess over all eligible releases, directions, controls and nine patterns. Preserve silent groups. Fit the nonnegative cutoff at rank ceil((group count + 1) × (1 − target)). Fixed calibration uses 504 groups from 36 other development seeds. Dynamic calibration uses 672 groups on 48 fresh development seeds. No timing labels or episode identifiers are passed to the models.
3. On test, count a group once if **any** reported lower limit above threshold exceeds its directional credit. The historical column instead uses the greatest prior or current displacement in that direction. This is a separate diagnostic. A later event never justifies an earlier statement.
4. Credit a supported shifted history only if the scheduled magnitude exceeds threshold, at least one claim exceeds threshold, every such claim is valid, and the corresponding control stays quiet at that threshold. The six-second count additionally requires the first such statement within six seconds of nominal onset. Denominators include silent cases, including incomplete ramps.

The dynamic panel uses independent magnitudes from 10 to 65 m and spatial onset offsets from −3 to +3 s relative to the nominal timing change. Ordinary and sustained use persistent shifts. Growth over two or five seconds, a three-second pulse and reversal after three seconds use ordinary timing. The drift and outage variants combine five-second growth with temporary state ageing plus a changing speed bias or a side receiver interruption. Recurrent combines five-second growth with up to three 1.5 s age increases, separated by 1.5 s. All traffic is local and synthetic.

Each panel reuses the same ten held optical clips under 120 timing draws. Standard errors pair all variants and arms within ten complete twelve-seed blocks. They measure timing variation on those clips. Generating the new dynamic panel took about 7 minutes 52 seconds of elapsed time with other work running. Its 32,400 test histories each span at most 16 simulated seconds. Three previously evaluated panels were rescored.

## Reproduction

Use the local optical cache and the earlier Rebound, Return and Cycle archives. Use fresh output names. Omit `--freeze` to reuse the published calibration.

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.shape_trials "$r/Cadence836" "$d/Shape" --until $until
python -m airwatch.history_results "$d" "$d/history.csv" --freeze "$d/history_floor.json"
python -m unittest airwatch.test_history_floor
```
