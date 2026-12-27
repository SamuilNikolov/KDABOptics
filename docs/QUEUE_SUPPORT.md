# Did the target experience the same delay?

In the [shared queue experiment](STATION_REPAIR.md), correcting every position after a receiver gap could create apparent displacement on an unaffected target. Here we use the target's own receipt intervals to weigh two hypotheses. Either the target underwent the same interruption, or the gap affected only the background.

**Timing helps when the target keeps reporting. A simultaneous outage is harder.** In the background-only delay condition, averaging over the two hypotheses reduced unshifted responses from 240 to 19 out of 960. With a 500 ms blackout on the target receiver and all background streams, the same rule still produced 199 responses. A delay of one emission period and one lost emission can give the same receiver timestamps.

[Aggregate results, including all nine policies and both horizons](metrics/pulse/queue_support.csv)

## Held first responses

Each cell gives strict hits out of 1,920 shifts and responses on 960 controls. A strict hit requires a verified camera link on a shifted observation, correct direction, error ≤5 m and silence on the corresponding control.

| Timing | Uncorrected | Always project after qualifying gap | Veto | Weighted mean | Confirm |
|---|---:|---:|---:|---:|---:|
| Ordinary | 565 / 2 | 563 / 2 | 567 / 2 | 564 / 2 | 564 / 2 |
| Shared queue | 129 / 212 | 453 / 12 | 437 / 24 | 443 / 21 | 300 / 21 |
| Shared queue and drifting speed | 127 / 189 | 367 / 12 | 358 / 24 | 337 / 19 | 236 / 19 |
| Irregular emissions and queue | 149 / 213 | 468 / 11 | 442 / 29 | 430 / 16 | 306 / 16 |
| Full-period queue | 65 / 358 | 475 / 19 | 451 / 34 | 410 / 28 | 222 / 28 |
| Background queue only | 565 / 2 | 217 / 240 | 476 / 53 | 534 / 19 | 534 / 2 |
| Background blackout | 565 / 2 | 199 / 231 | 461 / 52 | 529 / 19 | 530 / 2 |
| Shared receiver blackout | 505 / 2 | 187 / 237 | 220 / 220 | 323 / 109 | 324 / 2 |
| 500 ms receiver blackout | 497 / 2 | 64 / 357 | 94 / 329 | 160 / 199 | 162 / 2 |
| Older state before emission | 112 / 250 | 114 / 241 | 112 / 243 | 113 / 250 | 112 / 250 |

Compared with unconditional projection after a qualifying gap, the weighted mean gained 16.51 percentage points in strict hits under background-only delay (paired SE 1.49) and reduced control responses by 23.02 points (SE 1.63). On a genuine shared queue it lost 0.52 points in hits (SE 0.93) and added 0.94 points in control responses (SE 0.43). On a full-period queue it lost 3.39 points in hits (SE 1.36).

Against the simple target-receipt veto, the mean gained 3.02 points in strict hits for a background-only delay (SE 0.51) but lost 2.14 points in a full-period queue (SE 1.02). Confirmation protected against an unrelated interruption at the cost of missing real shifts when an age step obscured them. None of the policies settled the case of a position already old before transmission. Do not infer interference from these indications.

## Model

Freeze the first qualifying closed interruption across twelve synthetic background streams, as in the projection study. Approximate the local background as Poisson with observed rate r. Given an empty gap of width w and a candidate delay d, assign weight proportional to exp(−r(w−d)) for each admissible start time. Use a uniform grid from 10 to 800 ms in 10 ms increments restricted to d below w.

Under the shared hypothesis a target interval must contain the interruption. Intersect each target interval with the background gap. Its admissible start window is the positive part of the overlap minus d. Multiply that window length by the density ratio for a target interval shortened by d versus its observed duration. Model the interval as a mixture over one to ten nominal 500 ms cycles with 20% loss. Mix 65% normal timing error at 50 ms with 35% at 90 ms times the square root of the number of cycles, adding a small density floor. Average over admissible starts and durations. This approximates a likelihood ratio. Real emission schedules, losses, receiver coverage and the odds of sharing a queue are unknown.

Use only delivered target observations up to four seconds either side of the gap. Freeze the evidence once receipts bracket it. Until then, the weighted rule makes no correction. The mean uses equal prior odds and projects by the weighted duration. Firm projects by the conditional mean only when the sharing weight reaches 0.8. Skeptical uses a 0.1 prior instead of 0.5. The original veto uses the presence of a target receipt more than 40 ms inside both edges.

Confirm waits for the first optical responses under both the original and weighted positions and retains the weighted estimate only if the signs agree. Minimum retains the smaller absolute first estimate instead. Confirm-firm uses the hard cutoff alternative. These are two interpretations of the same camera and target, so their agreement is dependent. The later release is charged and both associations must be correct for credit. At revision, retain the chosen branch's own update through 3.5 seconds. Verification and injected timing never enter the selection rules.

## Design and reproduction

The two new blackout controls remove only reception of messages during a common interval. They leave the 1 Hz API and the underlying position unchanged. The earlier background-only blackout instead leaves the target's receiver functioning. Use 96 independent timing draws on ten held synthetic clips and the frozen 12-stream threshold. Eight timing blocks each cross four sizes and three offsets. Standard errors concern timing variation conditional on these views. The 241,920 policy arms from the six primary methods cover at most 16 s each. Identical position sequences reuse the same optical replay. The run took about 5 min 50 s of wall time.

```powershell
$r = 'Results/Recognition/weather'
$until = [DateTimeOffset]::UtcNow.AddHours(2).ToString("o")
python -m airwatch.gap_trials "$r/Cadence836" "$r/QueueSupport" --until $until
python -m airwatch.gap_results "$r/QueueSupport" "$r/queue_support.csv"
python -m unittest airwatch.test_queue_support
```
