# Keep processing the next image during stereo fusion

**With 8 ms of additional downstream work per frame, allowing two stereo pairs in flight reduced simulated 95th percentile completion age from 632 ms to 38 ms.** Only three frames took more than 100 ms, down from 795. A third pair gave no further improvement at the displayed precision. This uses the [recorded service times](STEREO_BUDGET.md) with ideal overlap and no processing contention.

[Stage timings](metrics/stage_costs.csv) · [All 252 comparisons](metrics/stage_recovery.csv) · [Queue implementation](../airwatch/stereo_stages.py) · [Verification](../airwatch/stage_report.py)

## Same work, different overlap

Each eye has an ordered worker. A third worker waits for both eye outputs before processing the stereo pair in order. Permit the camera workers to begin the next pair while stereo processing continues, up to the in-flight limit. Put the extra 8 ms on the stereo worker. A full pipeline delays admission while retaining the original exposure time. All 7,169 available pairs per schedule eventually complete, so this still assumes upstream buffering. The 31 absent exposures stay absent.

The split variant also moves second-eye registration and preparation onto a separate ordered worker ahead of inference. It permits three pairs in flight. Each stage uses recorded costs, and each completion depends only on the relevant inputs and previous completions. The service columns give the isolated cost of a single stereo pair. The age columns include any wait for admission or a busy stage.

| Additional 8 ms | Completion p95 | Worst age | Over 50 ms | Over 100 ms | 1 Hz usable with 50 ms wait |
|---|---:|---:|---:|---:|---:|
| One pair | 631.54 ms | 2,577.58 ms | 1,086 | 795 | 2,232 |
| Two pairs | 38.22 ms | 111.57 ms | 27 | 3 | 2,896 |
| Three pairs | 38.22 ms | 111.57 ms | 27 | 3 | 2,896 |
| Split preparation | 38.11 ms | 111.57 ms | 14 | 1 | 2,905 |

Without extra work, permitting two pairs reduced single-frame deadline misses from 100 to 93. Split preparation reduced them to 64. All schedules use the same 15 recordings and the same 256 simulated radio histories per recording. Rerunning both detectors concurrently is needed to measure contention and actual wall time.

## Use a completed failure to stop extrapolation

For a 10 Hz query, take the most recent available state within 200 ms and advance it using optical velocity. The revised rule checks whether any subsequent query up to the target time had **already finished without a fit** by the deadline. If so, withhold the projection. A delayed or missing image carries no such information. The stricter history rule additionally requires three consecutive finished estimates ending at the projection source. Neither rule can use an unfinished result, a later exposure, an aircraft identifier or ADS-B.

| One pair, no extra work | Positions | Projections | New errors ≥20 m on previously missing ticks | All ≥20 m | 1 Hz usable |
|---|---:|---:|---:|---:|---:|
| Offline exact epoch | 1,601 | 0 | 0 | 24 | 2,908 |
| One frame then project | 1,616 | 38 | 5 | 30 | 2,938 |
| Stop after failure | 1,608 | 30 | 0 | 25 | 2,930 |
| Require three estimates as well | 1,607 | 29 | 0 | 25 | 2,925 |
| Wait 50 ms then stop after failure | 1,608 | 10 | 0 | 24 | 2,930 |

With one frame to wait the new rule withheld eight projections. It removed all five large errors on previously missing ticks, including the 55.86 m miss. One estimate on a shared tick still crossed the 20 m threshold. Even without projections the worst error was 50.07 m. The rule was developed from this failure and needs a separate test.

Under the extra work, two pairs with the 50 ms stop rule preserved all 2,908 offline radio comparisons and added 22, using 12 projected states. There were 24 large position errors, the same cases as offline. Of 2,930 eligible histories, 1,563 and 2,784 detected the −25 and +25 m shifts respectively. There were no false directions at zero shift. These are conditional results on synthetic tracks with independent timing readings. Repeat draws share underlying passages and do not measure field reliability.

The [paced stereo test](PACED_STEREO.md) runs both eye detectors and the grouping worker together to measure the gap between simulated and actual completion times.

## Reproduction

```powershell
python -B -m airwatch.stereo_stages Results/rotation.sqlite Results/deadlines.sqlite Results/stages.sqlite
python -B -m airwatch.stage_report Results/stages.sqlite Results/stage-summary
python -B -m unittest airwatch.test_stereo_stages
```

The local version 1 store verifies the original schedules and decisions against the deadline study. It preserves individual stage timestamps in seconds, full per-query outcomes with metre and metre-per-second residuals, and radio intervals with their original draw keys. Use recording digest, queue and slot for the pipeline view. Compare positions and evidence by policy and tick or draw. In the summary, `far_added` counts new large errors on missing ticks, `far_crossed` counts shared ticks newly over the limit and `far_no_longer` includes both improved and lost estimates. The three columns reconcile with the offline total. The offline row repeats for each queue and must be counted only once per recording.
