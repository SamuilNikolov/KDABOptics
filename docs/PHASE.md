# Timing changes on irregular receiver clocks

The [original switch](RECEIPT_SWITCH.md) confused routine accumulated jitter with a shared increase in delay. This experiment asks whether treating that jitter as a competing explanation can preserve the camera detector's sensitivity. A [separate test](STATION_GAP.md) adds anonymous timing from other streams.

[All counts and paired uncertainties](metrics/pulse/phase.csv) · [Frozen parameters](metrics/pulse/phase.json)

## Held results

**The new model recovered 219 accurate responses under accumulating jitter when there was no queue. It also missed the actual queues on those clocks.** Without a queue, the change from 541 to 760 strict hits corresponds to +9.13 percentage points (paired SE 0.89). With a queue, strict hits fell 2.46 points (SE 0.66) and responses on unshifted controls rose 16.83 points (SE 1.37).

Each cell gives strict hits out of 2,400 shifts followed by responses on 1,200 unshifted histories.

| Condition | Reference | Original switch | Reset |
|---|---:|---:|---:|
| Ordinary | 754 / 0 | 747 / 0 | 750 / 0 |
| Shared queue | 190 / 286 | 238 / 73 | 234 / 66 |
| Queue and speed drift | 188 / 255 | 227 / 72 | 227 / 66 |
| Renewal | 762 / 0 | 541 / 0 | 760 / 0 |
| Renewal and queue | 199 / 293 | 258 / 87 | 199 / 289 |
| Wander | 753 / 0 | 699 / 0 | 753 / 0 |
| Older state | 178 / 328 | 179 / 324 | 182 / 323 |
| Full-cycle delay | 77 / 491 | 80 / 486 | 84 / 486 |

Across the 13 equally represented conditions, the reset rule gained 201 strict hits but produced 233 additional control responses relative to the original switch. The learned timing gate gave 4,800 hits and 1,996 control responses versus 4,906 and 1,631 with reset. Recalibrating the original joint statistic on the wider range of clocks gave 4,735 and 2,022. The simulation supports keeping the alternatives available for comparison. It provides no universal switch. Generating the shared development and evaluation replays took about 8 min 26 s of wall time.

## Timing models

A receiver provides position receipts at a nominal 2 Hz alongside the simulated 1 Hz API. At the instant a camera-supported screen could respond, use the most recent 32 distinct, already delivered receiver timestamps from the last 18 seconds. Only their spacings enter the new detector. Fewer than eight receipts leave the ordinary detector active.

* **Stable phase** assumes each timestamp modulo 500 ms clusters around one unknown phase. The model uses a von Mises density with concentration 5 and integrates over a uniform phase. For a segment of length n with unit-vector sum Z, the log density relative to uniform is log I₀(5|Z|) − n log I₀(5).
* **Reset** allows one change, with uniform weight across splits leaving four receipts on each side. Average the split likelihoods before taking the logarithm. Compare this to an equal mixture of the stable model and an accumulating jitter model.
* **Accumulating jitter** uses wrapped normal increments of 65 ms times the square root of estimated elapsed cycles, capped at 180 ms. Round each interval to the nearest number of cycles with a minimum of one. Mix in 2% uniform noise. The approximation conditions on inferred cycles and cannot resolve a whole lost cycle.
* **Alternatives** compare the reset only to stable phase, use a maximum standardized gap, recalibrate the original joint score or fit regularized logistic regression on twelve timing summaries. No model receives the clock origin, target identity, reported displacement or true change time. The likelihood statistic is a ranking score and has no calibrated posterior interpretation.

Use the conservative physical scan instead of the ordinary camera detector only when the current prefix exceeds the chosen cutoff. Reconsider this switch at each release until the first response. The alternative blend changes the optical scan. All arms use the same delivered frames.

## Evaluation

The primary comparison uses reset with the physical scan versus the frozen original joint switch, on ordinary and accumulating clocks, with and without queue onset. The 1 Hz API, loss, changing velocity error, 160–640 ms queue and camera association follow the [original study](RECEIPT_SWITCH.md). A strict hit requires a verified first response on a shifted observation, correct sign, error at most 5 m and a silent matched unshifted arm. Missing and early responses remain in the denominator. The simulator rejoins stored relative times to exact release ticks, rejects collisions and verifies the original timing statistics bit for bit.

Development uses 14 clips. Train the timing classifier on 16,445 eligible prefixes from 24 seeds, labeled by whether the scenario has a queue, including some prefixes before the change. Use another 12 seeds for each 98th percentile cutoff on the maximum per history across eligible releases, retaining silent histories. Include ordinary timing, velocity drift, high loss, renewal and wander in calibration. The regular variants omit renewal and wander there. These percentiles control selection frequency on development histories.

Use 120 fresh timing seeds on ten separate synthetic camera clips. Each of ten blocks crosses four magnitudes (15, 25, 40 and 60 m) with three relative onset times. All methods share the same paired histories. Standard errors capture variation across timing blocks conditional on the reused clips. The full replay contains 46,800 held arms of at most 16 s each.

## Reproduce

Use an existing local optical cache, unused paths and a deadline within ten hours. The replay CLI takes local keyed events with the same format as the original switch. An insufficient history returns a null timing score when the reference responds.

```powershell
$r = 'Results/Recognition/weather'
$until = [DateTimeOffset]::UtcNow.AddHours(2).ToString("o")
python -m airwatch.phase_trials "$r/Cadence836" "$r/Phase" --until $until
python -m airwatch.phase_results "$r/Phase" "$r/phase_dev.csv" --train "$r/phase.json"
python -m airwatch.phase_results "$r/Phase" "$r/phase.csv" --evaluate "$r/phase.json"
python -m airwatch.receipt_switch_stream --clock phase --events episode.jsonl --id TARGET
python -m unittest airwatch.test_phase airwatch.test_receipt_switch
```
