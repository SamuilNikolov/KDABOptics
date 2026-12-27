# Projecting a position through a suspected shared queue

The [target timing follow-up](QUEUE_SUPPORT.md) weighs evidence for sharing a queue and tests receiver blackouts that mimic an interruption.

The [background timing study](STATION_GAP.md) switched optical screens when a group of anonymous receiver streams went quiet. This study asks whether estimating and removing the delay before camera association improves the measured displacement. A common receiver path is a simulation assumption. A dropout can produce the same timing pattern, so this is an offline experiment.

## Results

**Projection worked well when the target and the other twelve streams went through the same queue. It also created apparent shifts on a clean target when only the other streams were delayed.** Treating the interruption as proof of a shared delay would be unsafe for this diagnostic.

Each cell gives strict first hits out of 2,400 shifts followed by responses on 1,200 unshifted controls. The [full comparison](metrics/pulse/station_repair.csv) includes first and revised estimates, all sizes and the target-receipt veto.

| Condition | Uncorrected | Projected with 12 clocks |
|---|---:|---:|
| Ordinary | 765 / 1 | 744 / 1 |
| Shared queue | 188 / 285 | 603 / 18 |
| Shared queue with speed drift | 182 / 248 | 511 / 17 |
| Irregular emissions with queue | 196 / 284 | 620 / 25 |
| Full-period delay | 70 / 454 | 636 / 31 |
| High loss and queue | 139 / 226 | 394 / 27 |
| Target only | 188 / 285 | 190 / 268 |
| Background only | 765 / 1 | 273 / 310 |
| Background blackout | 765 / 1 | 259 / 309 |
| Half sharing | 188 / 285 | 208 / 257 |
| Staggered change | 188 / 285 | 315 / 133 |
| Older state | 172 / 328 | 178 / 317 |

On shared queue onset, the strict hit rate increased by 17.29 percentage points (paired SE 1.11) and the control rate fell by 22.25 points (SE 1.05). For a full cycle the changes were +23.58 (SE 0.90) and −35.25 (SE 1.20). With background-only delay the control rate rose by 25.75 points (SE 1.03). The target-receipt veto cut these 310 responses to 61, but under a genuine shared queue that veto raised unshifted responses from 18 to 36. The comparison took about 17 min 56 s of wall time for 302,400 replay arms on the laptop alongside other work.

## Method

Use the previously calibrated gap statistic on ordered releases from the keyed 1 Hz position bridge. Freeze the first largest gap that exceeds threshold and has a receipt at the far end. A gap still in progress never qualifies. Use only receipts delivered by that release. For positions timestamped at or after the gap midpoint, project the reported position along the reported velocity by the estimated age, capped at 800 ms. Earlier positions stay unchanged. Preserve the original release times and run the optical association separately for each sign, control and method.

The primary estimate uses twelve additional synthetic clocks and subtracts twice the mean receipt spacing from the gap duration. That estimates the unobserved time between the last receipt and the beginning of the interruption plus the wait for the first receipt after it. This is a heuristic for independent, roughly stationary traffic. Compare the entire gap, 65% of the corrected duration, four or 32 sources and a veto when the target already has a receipt more than 40 ms inside both gap edges. The veto applies only to the current and subsequent releases. Previous decisions remain intact.

## Evaluation plan

Compare repair12 versus raw at the first camera decision for shared queue onset and a full-period queue. Treat background-only delay and a background blackout as primary negative controls. Report every case including target-only delay, partial sharing, non-simultaneous interruptions, drift, loss, older state, stable clocks and irregular renewal. Use 120 new timing draws on ten held clips, with a matched zero and both signs. Each independent block of twelve seeds crosses 15, 25, 40 and 60 m with three relative switch times. Paired standard errors quantify timing variation on these same views.

A strict hit requires correct optical association at the first response on a shifted observation, correct initial and evaluated signs, ≤5 m absolute error and silence on the paired control. Report the first estimate and its revision up to 3.5 s later. The six-second criterion uses the first response time. Each history runs for at most 16 simulated seconds.

```powershell
$r = 'Results/Recognition/weather'
$until = [DateTimeOffset]::UtcNow.AddHours(2).ToString("o")
python -m airwatch.station_repair_trials "$r/Cadence836" "$r/Repair" --until $until
python -m airwatch.station_repair_results "$r/Repair" "$r/station_repair.csv"
python -m unittest airwatch.test_station_repair
```
