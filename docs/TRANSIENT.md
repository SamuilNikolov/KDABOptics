# When clearing a delay looks like a forward jump

The [next experiment](BACKWARD.md) tests backward shifts against matched 1.8 s and 2.8 s age limits and quantifies the ambiguity on straight tracks.

**A short lag that clears caused most of the false alarms in a transfer test.** In 1,200 unchanged tracks with a 2.5 s burst of extra lag, the [earlier camera and API screen](API_HIDDEN.md) flagged 317. Giving it the exact emission time on the same reports produced 320 flags. Training on a wider mix of timing conditions and calibrating on the hardest development panel reduced those counts to **3 and 2**. Knowing when a report went out still leaves the age of the position inside it unknown.

These are synthetic first alerts. A discrepant position alone cannot identify spoofing, jamming or the reason a report is stale. Camera misalignment can still look like a displacement. No live default changed.

[First alerts](metrics/pulse/transient.csv) · [Paired changes](metrics/pulse/transient_contrasts.csv) · [Earlier panels](metrics/pulse/transient_held.csv) · [Intervals](metrics/pulse/transient_interval.csv)

## Try it locally

```powershell
python -m airwatch.transient_stream --demo 0
python -m airwatch.transient_stream --demo 110
python -m airwatch.transient_stream --demo 110 --interval group
python -m airwatch.transient_stream --demo -110
```

The straight 55 m/s example adds 0.8 s of hidden age for three reports. With a persistent +110 m change starting at 8.2 s, the first candidate at 10.2 s becomes available at 10.64 s. The estimate is +118.31 m with an empirical range of +46.32 to +177.61 m. Neither the unchanged track nor the −110 m example triggers. Delayed positions already look displaced backwards. Silence cannot rule out a real discrepancy.

Use `--events file.jsonl --id ID` or `--events - --id ID` for the [same short local input protocol](API_HIDDEN.md). The screen uses the last eight linked fixes at most, clears history on a lost or reset link and emits at most one candidate per episode. A range overlapping the ±10 m margin gives an unresolved direction. The output concerns the comparison epoch, not the instant the program prints it.

## Matched experiments

Each test has 120 fresh timing seeds, ten held synthetic clips, nine conditions and three arms (unchanged, ahead, behind). Extra state age is 0.1–1.8 s. The displacement begins within ±3 s of the timing change. Equal weight goes to 10–25, 25–45, 45–65 and 65–120 m shifts. The nominal 1 Hz API has 15% loss, repeats, out-of-order arrivals, jitter, spikes and reported velocity drift. Most camera bearings are corrected with eight simulated landmarks. The two tests reuse the same held imagery. They test sensitivity to timing, not new visual environments.

* **Interface test** (861000–861119). Vary the timing source and the duration of hidden age on matched trajectories. Rounded API ages use 0.1 s steps. Exact emissions retain the same reports. The matched synthetic receiver has a 2.5 s outage and can change the accepted reports. None supplies true state sample times.
* **Stress test** (862008–862127). Compare a 2.5 s burst with alternating 1.5 s bursts, 1 s and 5 s bursts, separate velocity timing, doubled velocity drift, uncorrected camera yaw, 0.25 s age steps and combined yaw, drift and coarse ages. Yaw rotates existing bearings without rerendering a new image.

Counts below are false first alerts per 1,200 unchanged histories. Each cell shows the original count followed by the new count.

| Timing source | Age increases and stays high | Age starts high then clears | Brief increase then recovery |
|---|---:|---:|---:|
| Rounded API | 0 → 0 | 10 → 11 | 317 → 3 |
| Exact emission | 0 → 0 | 13 → 10 | 320 → 2 |
| Matched receiver | 2 → 0 | 25 → 7 | 248 → 1 |

On the old screen, switching from sustained to brief lag on the rounded feed increased false alerts by 26.42 percentage points (paired SE 1.49). Changing rounded to exact emission time during the burst changed them by only +0.25 points (SE 0.87).

## What the improvement costs

A supported first alert requires a verified link, the correct direction beyond 10 m at that time and a quiet matched control. This is an evaluation criterion. The live replay cannot see the control. Within 5 m also requires support. Both counts use **all 21,600 shifted histories**. Mean absolute error (MAE) uses supported alerts only. Groups count clip and seed pairs with any control hit among nine conditions.

| Test and screen | Controls / 10,800 | Groups / 1,200 | Supported | Within 5 m | MAE (m) |
|---|---:|---:|---:|---:|---:|
| Interface, original | 935 | 391 | 6,152 | 1,329 | 16.63 |
| Original with new worst cutoff | 23 | 13 | 1,348 | 259 | 30.76 |
| Mixed, pooled cutoff | 62 | 29 | 5,943 | 1,391 | 14.73 |
| **Mixed, worst cutoff** | **34** | **20** | **5,430** | **1,329** | **14.41** |
| Both checks, signed cutoffs | 22 | 10 | 5,659 | 1,310 | 15.25 |
| Stress, original | 2,864 | 552 | 6,477 | 1,199 | 20.34 |
| Original with new worst cutoff | 119 | 58 | 2,372 | 292 | 39.75 |
| Mixed, pooled cutoff | 205 | 110 | 7,227 | 1,635 | 15.71 |
| **Mixed, worst cutoff** | **155** | **86** | **6,650** | **1,530** | **15.22** |
| Both checks, signed cutoffs | 95 | 56 | 7,052 | 1,531 | 15.72 |

The replay uses **worst joint**. Relative to the original, the false alert rate fell 8.34 points (SE 0.47) on the interface test and 25.08 (0.55) on stress. Support changed by −3.34 (0.31) and +0.80 (0.80) points respectively. On the 4,703 and 4,449 histories supported by both, MAE fell 1.54 m (0.28) and 3.03 m (0.27). Their first alert times may differ. Paired SEs use ten blocks of twelve whole timing seeds, keeping the matched conditions and arms together. These estimates omit uncertainty about new camera sites and training runs.

* Only 931 of 5,430 supported interface alerts and 1,242 of 6,650 supported stress alerts were behind. Neither panel had a supported estimate within 5 m in the 10–25 m stratum.
* **142 of 155** stress control hits involved raw camera yaw (63 alone, 79 combined). The 2% group target failed under stress. Yaw alone added 5.17 points (SE 0.73) versus the corrected burst.
* In the earlier broad transfer panel, control hits fell from 777 to 27 and within 5 m rose from 1,549 to 1,677. Support fell from 7,564 to 7,174. On the original API panel support fell from 5,697 to 4,505 for just three fewer false alerts (17 to 14).

## Fit and uncertainty

The [network and cutoffs](metrics/pulse/transient_guard.json) use only development data. First halves of ApiHidden, SmallHidden and UntimedRange contribute 24, 18 and 12 seeds over 14 training clips, yielding 176,205 verified linked windows. The same 72 camera and motion inputs as the previous API model use lags 1, 3 and 7. A 32-unit tanh network fits the 10th, 50th and 90th residual percentiles over 24 epochs. No identity, scenario, hidden age, future measurement or absolute time is a predictor.

The score is how far the nearer outer quantile clears ±10 m, divided by the quadrature sum of 5 m and half the predicted width. A range crossing zero scores zero. Opposite development halves give 756 groups. Take the finite-sample 98th percentile of each group's maximum control score, either pooling panels or using the highest panel cutoff. Signed cutoffs allocate 1% to each side. Alternatives use the physical endpoint over 0–1.8 s of extra age, require that endpoint or a motion residual to agree beyond 10 m, require both, cap the score by physical evidence or demand two consecutive same-link confirmations.

For the [intervals](metrics/pulse/transient_interval.json), 48 additional development seeds (863004–863051) gave 3,789 first alerts across 483 nonempty groups. Calibrate at the 90th percentile of normalized error beyond the outer quantiles, requiring coverage of zero too for unverified links. Compare no expansion, fixed radius, pooled expansion, predicted sign, worst profile and the maximum error per nonempty group. All first alerts count, including false alerts.

| Test | Alerts | Range | Coverage ± SE (%) | Mean width (m) | Correct directions | Wrong directions |
|---|---:|---|---:|---:|---:|---:|
| Interface | 5,514 | Predicted sign | 92.20 ± 0.78 | 70.22 | 5,452 | 62 |
| Interface | 5,514 | Group | 98.28 ± 0.29 | 124.16 | 2,562 | 4 |
| Stress | 6,998 | Predicted sign | 88.85 ± 0.93 | 70.78 | 6,795 | 203 |
| Stress | 6,998 | Group | 96.83 ± 0.74 | 125.37 | 3,379 | 78 |

Directions require the entire interval beyond the margin. Unverified directional claims count as wrong. Remaining alerts are unresolved. The group method still missed at least once in 30/774 and 89/868 nonempty groups. Coverage is conditional on triggering and is empirical, with no guarantee under a new timing or camera distribution.

## Reproduction

The demos use the published model files. Full regeneration also needs the [previous local archives](API_HIDDEN.md), including their development splits. Use a fresh output path for training. Frozen files are never overwritten.

```powershell
$r = "Results/Recognition/weather"
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.interface_trials "$r/Cadence836" "$d/InterfaceCross" --until $until
python -m airwatch.transient_trials "$r/Cadence836" "$d/TransientAge" --until $until
python -m airwatch.transient_cal_trials "$r/Cadence836" "$d/TransientCal" --until $until
python -m airwatch.transient_results "$d" "$d/transient.csv" --panels cross stress --contrasts "$d/transient_contrasts.csv" --train --model "$d/transient_guard.json"
python -m airwatch.transient_results "$d" "$d/transient_held.csv" --panels api transfer small dynamic ramp cancel
python -m airwatch.transient_interval "$d" "$d/transient_interval.csv" --train --model "$d/transient_interval.json"
python -m airwatch.transient_stream_check "$d"
python -m unittest airwatch.test_transient_guard
```

On 27 Dec 2026 the interface and stress jobs each generated 32,400 histories of up to 16 simulated seconds. Wall times were 04:28:41–04:34:37 UTC (5 min 56 s) and 04:29:42–04:35:48 (6 min 6 s). Interval calibration generated 18,144 histories at 04:33:03–04:36:36 (3 min 33 s). These jobs overlapped.

Sequential replay of the first four seeds per test matched the batch first indices and amounts including both endpoints within 0.00001 m. The two runs issued 214 and 251 alerts in 1,080 histories each. CPU p95 per linked input was 0.758 and 0.729 ms across 11,132 and 11,221 calls. This excludes rendering, recognition, association and file input.
