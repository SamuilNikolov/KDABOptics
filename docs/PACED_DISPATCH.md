# Paced camera replay

The [first scheduling test](QUEUE_DEADLINES.md) found that a frozen set of discarded frames failed when the service costs changed. This follow-up chooses work as the clock advances during detection. The question is whether a short queue can deliver **more usable 1 Hz comparisons under a 100 ms camera budget** without creating more wrong directions, large position errors or misleading type labels.

## Fixed design

Use the four original Guarded recordings on which the historical replacement simulation discarded at least one pair. These are the crossing under three cloud layers, climb in backlight, departure at noon and raised-camera approach in backlight. This is a deliberately selected stress sample. Conclusions about the remaining 25 original views or the newer weather grid require separate measurements.

Emulate a 30 Hz source of compressed, paired images. The camera poses and exposures come from the archived files. The replay uses the host monotonic clock. Include decode, the synthetic change of camera orientation and zoom in the second view, registration, detection, association and fitting. Exclude model startup, file indexing, initial verification, rendering, network transit, feed reception, display and recording final results to disk. Each schedule has the same source slots and simulation epochs.

| Worker | Which exposure is next |
|---|---|
| FIFO | Process every common pair in order. |
| Latest | At each dispatch, take the most recent pair already available. Retain the original time and index of that pair. |
| Stride20 | Keep the first two of every three nominal input slots. Process those in order. |

Stride20 preserves each 10 Hz query opportunity and leaves up to 40 observations during a two-second acquisition window. Keeping only the 10 Hz query frames would provide at most 20 observations against a required 30 for the existing lock rule. The fixed stride may still lose support.

Run three blocks of four views and three policies. Rotate the order so each policy runs first, second and last once per view. This gives 36 service traces, four image pairs and four motion sequences. Repeated processing of identical imagery probes runtime variability. All policies use the same Guarded weights. The controller records the exact order, code and model digests, per-source digests, arrival slots and actual dispatch and completion times. It checks each release decision and rejects unexpected or modified outputs. No real-time setting changes during this test.

## Outcomes

Report the exact-exposure comparison with a 100 ms wait first, then the 100 ms wait with up to 200 ms of optical extrapolation. Include the four other [deadline rules](QUEUE_DEADLINES.md#measurement-rules) for comparison. Hold the trajectory selection, 1 Hz draws, clock errors, report losses and ±40 m displacements fixed. Score both missed opportunities and errors. A run that never locks still contributes all 131 queries and 256 draw histories per policy. Check current type votes alongside a 300 ms hold on each supported trajectory. The hold resets when the optical estimate is missing. The real-time budget is measured from the scheduled exposure of each target, and the position timestamp stays at the target epoch.

The local version 1 database has one row per execution in `runs`, all input pairs in `frames` including replacements and fixed omissions, and all `queries` and `comparisons`. Compare by view, block and policy with a common tick or draw. Retain rank within the block when examining host load. The release table contains counts pooled over all views by block, plus totals. Do not pool the extra totals again. Averages over supported estimates can shift because different samples are included.

## What happened in the three blocks

**Processing every input in order caused a backlog.** On the four selected recordings FIFO delivered 5,237 of 5,760 pairs more than 100 ms after their nominal exposure. The latest-pair worker delivered just one of 4,957 processed pairs late. Keeping two of every three exposures preserved more optical checks and introduced 98 late deliveries, all in one block.

[Worker totals and blocks](metrics/paced.csv) · [Matched changes by view](metrics/paced_transitions.csv) · [Timing effects](PACED_CLOCKS.md)

| Schedule | Processed / 5,760 | Delay p95 | Delay maximum | Positions / 1,572 | Correct +40 m / 3,072 | Correct −40 m / 3,072 |
|---|---:|---:|---:|---:|---:|---:|
| FIFO | 5,760 | 4,481 ms | 5,965 ms | 0 | 0 | 0 |
| Latest | 4,957 | 76 ms | 104 ms | 650 | 906 | 904 |
| Stride20 | 3,840 | 62 ms | 204 ms | 685 | 1,051 | 1,049 |

The primary comparison requires the exact image under a 100 ms deadline. The position denominator includes times for which the worker skipped a frame or the tracker supplied no position. The two-window 1 Hz comparison requires at least three usable reports in each window. Across all three blocks, only the climb and crossing produced usable comparisons. The departure and raised-camera approach failed even with unlimited waiting for exact optical solutions. This was a demanding subset selected after the earlier workload study.

At that same deadline, switching from Latest to Stride20 gained 284 and lost 139 correct +40 m directions on matched histories. Across the 611 position checks both workers answered, mean absolute along-runway error rose from 4.89 to 5.01 m. Latest was more consistent on worst-case processing lag. The fixed stride yielded more usable comparisons overall, although the final block lost 179 of its 410 previously usable histories. No default changed.

### Allowing a short prediction

| Schedule with 100 ms wait | Supported positions | Extrapolated | Absolute along error over 20 m | Usable histories | Current type correct / issued | Hold 300 ms correct / issued |
|---|---:|---:|---:|---:|---:|---:|
| FIFO | 16 | 16 | 7 | 0 | 0 / 0 | 0 / 0 |
| Latest | 729 | 79 | 30 | 1,170 | 514 / 520 | 598 / 604 |
| Stride20 | 750 | 65 | 27 | 1,284 | 551 / 554 | 599 / 602 |

Stride20 supplied 428 usable histories in each block with short prediction. Its absolute along errors above 20 m rose from 21 to 27. Under Latest the corresponding increase was 22 to 30. Both methods recovered the correct ±40 m direction for each usable final history in this predicted condition under the modeled clocks. The [longer label experiments](VOTE_PERSISTENCE.md) show why the apparent improvement from carrying a type on four selected recordings needs a wider check.

These are 36 timed executions on **four recordings**. The 3,072 histories per schedule are four views × three executions × 256 shared draws. The identical trajectories, image files and report sequences across executions limit the conclusions to the recorded workloads and this host. The test includes decode and camera movement simulation, which were excluded from the earlier service trace. It measures the local camera pipeline separately from the live Unreal renderer and network.

## Reproduction

Use one process and one numerical library thread, with the pair of camera workers inside the replay. Start with a new local output path. Set a deadline in the future with a UTC offset. A `STOP` file in the destination, its parent or any directory passed with `--stop-dir` prevents further runs. The controller also checks during processing and needs three minutes remaining to start a new run. For a partial campaign, the same command validates the existing runs and continues in the original order.

```powershell
$end = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -B -m airwatch.paced_dispatch Results/PixelPair/pair Results/Paced --until $end
python -B -m airwatch.paced_results Results/Paced Results/paced.sqlite Results/paced.csv
python -B -m airwatch.paced_transitions Results/paced.sqlite Results/paced_transitions.csv
python -B -m airwatch.check_paced
python -B -m unittest airwatch.test_paced_dispatch airwatch.test_paced_results airwatch.test_paced_clocks
```

[Controller](../airwatch/paced_dispatch.py) · [Scorer](../airwatch/paced_results.py) · [Research tickets](TICKETS.md)
