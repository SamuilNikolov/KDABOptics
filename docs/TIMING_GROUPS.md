# Which timing results survive removing one simulated flight?

A sustained 100 ms of omitted age cost 1,114 forward detections at +25 m across the five KDAB passages. No history gained a detection. **All five passages lost sensitivity.** The average loss was 29.01 percentage points. Removing any one passage left a loss of at least 25.07 points.

The 22 false directions at zero displacement under 250 ms of omitted age tell a different story. Every one came from the same passage. Omitting that passage erased the entire effect. The random-draw interval alone hides this dependence.

[Paired results](metrics/timing_groups.csv) · [Grouping and resampling](../airwatch/timing_groups.py) · [Study](../airwatch/timing_group_study.py) · [Clock faults](AGE_FAULTS.md)

## Two sources of variation

Each change below is a difference in percentage points across 3,840 scheduled histories, including missing outcomes. The two right columns change different parts of the experiment.

| Change in timing | Outcome | Difference | Omit one passage | Repeat the noise draws |
|---|---|---:|---:|---:|
| Primary, 0 to 100 ms hidden | Correct at +25 m | −29.01 | −31.32 to −25.07 | −31.55 to −26.61 |
| Primary, 0 to 250 ms hidden | Wrong at 0 m | +0.57 | 0 to +0.72 | +0.36 to +0.81 |
| Primary, 0 to 500 ms hidden | Wrong at 0 m | +24.11 | +16.21 to +30.01 | +22.29 to +26.02 |
| Primary to sparse independent votes, 500 ms | Correct at +25 m | +55.73 | +50.39 to +67.81 | +51.64 to +59.71 |
| Independent to 10% shared delay, 1.5 s | Correct at +25 m | −37.29 | −45.67 to −33.40 | −40.10 to −34.35 |

**Omit one passage** removes the aircraft trajectory together with all three skies and all 256 draws. The range is a sensitivity check. Each passage is also a different aircraft and geometry, so the comparison cannot separate those effects.

**Repeat the noise draws** gives the 2.5th and 97.5th percentiles of 4,096 paired bootstrap means with seed 485822. A draw includes all 13 receipt opportunities and the same weather, passage, method and shift comparisons. A common set of column multiplicities resamples 256 draws with replacement. Only timing, packet and position noise sampled by the experiment are represented. Images, optical errors, detector completion and aircraft trajectories are fixed. These are conditional Monte Carlo intervals. They cannot establish field detection rates.

## Coverage changes the question

For +25 m under a 500 ms primary error, switching to sparse independent votes raised the rate from zero to 55.73% across all scheduled histories. Restricting the comparison to the 3,284 histories with both methods supported raises that figure to 65.16%. Giving each of the five passages equal weight within that subset yields 59.48%. Support depends on the optical and timing records. Use the scheduled denominator to evaluate overall performance.

## Reproduction

```powershell
python -B -m airwatch.timing_group_study Results/freshness-cases.sqlite Results/age-faults.sqlite Results/timing-groups.sqlite Results/timing_groups.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_timing_groups
```

The [parent study](AGE_FAULTS.md#paired-design-and-reproduction) defines all inputs. Each comparison name gives the rule, sustained hidden milliseconds and optional auxiliary fault. A zero means the no-delay control. The local v1 archive retains group membership, the 4,096 × 256 uint8 multiplicities, per-passage omission summaries and paired differences (5 × 3 × 256 signed int8). Values −1, 0 and 1 denote lost, unchanged and gained events. Code 2 denotes exclusion. Use the [screen unpacker](../airwatch/screen_study.py) and join parent decisions by take ID for full sequences and missing reasons.

The CSV contains 30 contrasts, each with seven shifts. Rates are percentages. Delta is the equal-passage alternative minus reference in percentage points. Scheduled means also equal the pooled history means because the panel is balanced. The both-supported comparison needs at least one non-missing confirmation opportunity on each side in that history, possibly at different receipts. It can include unresolved votes. Empty groups are counted and excluded from conditional means. Noise intervals are calculated for complete panels only. Correct and wrong are separate ever-events and can overlap. Correct-only excludes any wrong category. Opposite counts actual direction reversals outside the ±20 m boundary. Gained, lost and retained refer to the event named in each row, including errors. This study changes no real-time decisions.
