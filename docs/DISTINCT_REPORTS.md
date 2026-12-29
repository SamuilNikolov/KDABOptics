# Confirming a shift with two separate reports

**Allowing one missed opportunity between agreeing packet votes raised +25 m confirmations from 1,696 to 2,142 of 3,840 histories.** With sparse independent timing, 2,124 of those 2,142 histories had no wrong decision after the change. The same rule produced more false directions just inside the 20 m threshold.

[All matched comparisons](metrics/distinct.csv) · [Confirmation logic](../airwatch/distinct_reports.py) · [Replay](../airwatch/distinct_study.py) · [Parent experiment](ROLLING_EVIDENCE.md)

## Avoid counting the same reports twice

A five-packet window can produce two consecutive decisions using mostly the same observations, even when no new measurement arrived. Test its repeated output against a rule that needs a decisive *current* measurement and an earlier, distinct, agreeing packet. The vote still requires three usable reports in the last five. A conflicting decisive reading breaks the run. A missing or unresolved reading between agreeing votes can be skipped within the allowed span. There is no fresh confirmation when the current vote is absent.

The rules run continuously through the change. They receive no onset marker. Score the first confirmed decision reaching the correct side during seven post-change opportunities. A history that never confirms is censored. Separate packets can have correlated errors and source times. The term distinct refers to scheduled packets.

| Sparse timing, +25 m onset | Confirmed | No confirmation | Any wrong decision | Correct with no wrong decision | Median seconds among confirmed |
|---|---:|---:|---:|---:|---:|
| Repeat the five-report window | 2,080 | 1,760 | 2,230 | 716 | 4.05 |
| Two consecutive current votes | 1,696 | 2,144 | 41 | 1,695 | 3.05 |
| Two in three | 2,142 | 1,698 | 90 | 2,124 | 3.04 |
| Two in four | 2,276 | 1,564 | 97 | 2,257 | 3.05 |
| Three in four | 1,089 | 2,751 | 24 | 1,089 | 3.06 |

The repeated window confirmed 22 of those 2,080 histories without two matching post-change current votes by confirmation time. Two in three had zero such cases. A wrong decision includes an inside-band confirmation after a genuine shift. A history may have both wrong and correct decisions at different times.

For −25 m onset, two in three confirmed 1,929 histories, compared with 1,556 for consecutive votes. Some 314 histories had a wrong call versus 230 for consecutive votes. On return from +25 m, 906 histories had a prior positive confirmation under both rules. Two in three confirmed a return inside the band in 792 of those histories versus 694 for consecutive votes.

## Check the costs

* The no-displacement sparse control produced zero false directions for all these rules. At a +15 m displacement still inside the band, two consecutive votes produced 203 false directions, two in three produced 247, two in four produced 275 and three in four produced 85. Each count is the number of histories with at least one incorrect confirmation.
* Under the sparse schedule with one corrupt auxiliary timestamp at the change, the no-shift test gave zero false directions for these rules. Under a shared stale clock, two in three gave **611**, compared with 495 for consecutive votes. Requiring three in four reduced this to 263.
* When independent timing was always present, two in three confirmed +25 m in 2,949 histories, including 2,849 without a wrong decision. Their overall conditional median time was 2.05 s. These comparisons hold the physical camera evidence fixed.

The study reuses five simulated passages with three skies, and the same 256 error histories per recording. It does not measure false alarms per hour or identify a cause. The near-threshold behavior and common clock failures argue against changing the live defaults on these results alone.

## Reproduction

```powershell
python -B -m airwatch.distinct_study Results/rolling.sqlite Results/confirm.sqlite Results/distinct.csv
python -B -m unittest airwatch.test_distinct_reports
```

The version 1 database keeps 253,440 scenario histories, each with the current vote and six nine-decision sequences in the [parent encoding](ROLLING_EVIDENCE.md#reproduce-and-analyze). Check the reproduced no-displacement controls before adding the ±15 m tests. Join on recording, draw and clock with a separate event and shift column. Added and lost counts use consecutive current votes as the reference. The first two outputs are pre-change, so a three-vote rule has no chance to confirm before the change. The reported median uses the actual first affected receipt as zero plus a 50 ms decision budget.
