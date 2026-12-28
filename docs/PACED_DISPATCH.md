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

## Reproduction

Use one process and one numerical library thread, with the pair of camera workers inside the replay. Start with a new local output path. Set a deadline in the future with a UTC offset. A `STOP` file in the destination, its parent or any directory passed with `--stop-dir` prevents further runs. The controller also checks during processing and needs three minutes remaining to start a new run. For a partial campaign, the same command validates the existing runs and continues in the original order.

```powershell
$end = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -B -m airwatch.paced_dispatch Results/PixelPair/pair Results/Paced --until $end
python -B -m airwatch.paced_results Results/Paced Results/paced.sqlite Results/paced.csv
python -B -m unittest airwatch.test_paced_dispatch airwatch.test_paced_results
```

[Controller](../airwatch/paced_dispatch.py) · [Scorer](../airwatch/paced_results.py) · [Research tickets](TICKETS.md)
