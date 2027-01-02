# How well timed were the pairs behind a warning?

**In 3,195 of 11,102 usable windows, none of the contributing exposures was within 50 ms of the epoch represented by its report.** With 100 ms of added age this count rose to 7,739. Every exposure was within 50 ms of the time the monitor had requested. The difference arises because the monitor had an estimate of report age.

[Retrospective plan](PROJECTION_EPOCH_SUPPORT_PLAN.md) · [Counts by number of pairs](metrics/projection_epoch_support.csv) · [Calculation](../airwatch/projection_epoch_support.py) · [Tests](../airwatch/test_projection_epoch_support.py)

## What did the comparison count?

The primary Guarded replay matched [37,823 requests](PROJECTION_CLOCK_AUDIT.md) across the 55 recordings of nine simulated passages. There were 15,840 scheduled windows. Of these, 4,451 had no pair and 287 had just one. The other 11,102 windows supplied 37,536 pairs to the scores. The control, 25 m forward and 25 m rightward cases used identical pairs at both report ages. Each condition used the frames selected by the original monitor.

After scoring, we marked a pair when the absolute difference between the selected exposure and the simulated position epoch was at most 50 ms. This uses simulation truth only to describe the archived decisions. We kept every score unchanged. A missing pair contributes to neither the marked count nor the number of contributing pairs.

| Report age | Pairs within 50 ms of their epochs | Usable windows | Control warnings | Quiet controls | New forward | New rightward |
|---|---|---:|---:|---:|---:|---:|
| Nominal | All | 3,053 | 181 | 2,872 | 264 | 2,872 |
| Nominal | Some | 4,854 | 314 | 4,540 | 374 | 4,540 |
| Nominal | None | 3,195 | 261 | 2,934 | 282 | 2,934 |
| Extra 100 ms | All | 1,332 | 101 | 1,231 | 113 | 1,231 |
| Extra 100 ms | Some | 2,031 | 125 | 1,906 | 155 | 1,906 |
| Extra 100 ms | None | 7,739 | 544 | 7,195 | 430 | 7,195 |

“Some” excludes windows in which every pair met the tolerance. Each new warning requires an originally quiet control at the corresponding age. A window can move between rows when the simulated epoch changes. For example, 430 and 282 describe two different sets of windows. Subtracting them does not give the change in warnings on a fixed set of poorly timed comparisons.

At nominal timing 27.50% of usable windows had every pair within tolerance. Omitting each passage in turn gave 27.25–27.74%. With added age the corresponding fraction was 12.00% (11.68–12.33%). These ranges describe sensitivity to the nine passages. They do not measure uncertainty on future traffic.

The number of contributing pairs matters. At nominal timing, all pairs met the tolerance in 473 of 1,389 two-pair windows, 1,176 of 4,094 three-pair windows and 1,404 of 5,619 four-pair windows. Requiring at least two marked pairs regardless of the other pairs gave 5,929 windows at nominal timing and 2,562 with extra age. Recomputing a score from just the marked pairs would change the experiment.

## The same exposure at two report ages

Of the 37,536 contributing pairs, 18,798 met the tolerance at nominal timing and 8,049 at increased age. None met it at both ages. A single exposure could be within 50 ms of both epochs only at their exact midpoint. This leaves 10,689 pairs outside both intervals. Counts over all matched requests were 18,900 and 8,101, respectively, including the 287 isolated pairs.

These are retrospective timing labels. They cannot establish that a given warning was caused by latency. A live camera cannot recover the simulated epoch. The [proposed rooftop protocol](ROOFTOP_EPOCH.md) checks independent time evidence on each position and retains inconclusive comparisons. This sample also differs from the [11,092 windows](PROJECTION_AGE_PAIRS.md) that remained usable over a range of image request offsets.

## Reproduction

~~~powershell
python -B -S -m airwatch.projection_epoch_support
python -B -S -m unittest airwatch.test_projection_epoch_support
python -B -S -m airwatch.projection_epoch_support ARCHIVE_DIRECTORY
~~~

The first two commands use only the standard library and public files. They check the partitions against the published warning and exposure totals, including the inclusive tolerance and cases without a decision. The last command requires the private pixel-clock and report-projection v1 archives. It verifies the link between them and reconstructs the forty rows. In the CSV, only the fifteen `cell` rows per age partition the schedule. The other five rows summarize usable windows and overlap. The `both` and `either` columns count pairs meeting the criterion at both ages or their union, respectively.
