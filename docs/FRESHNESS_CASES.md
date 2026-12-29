# What happens when a 1 Hz report looks newer than it is?

**With the primary timestamp alone, an extra 100 ms of sustained hidden age reduced correct +25 m confirmations from 2,982 to 1,868 of 3,840 histories.** No false direction appeared on the matching zero-shift controls. A zero-shift test alone would have missed this loss of sensitivity.

[All age patterns and weather](metrics/freshness_cases.csv) · [Independent-vote comparison](metrics/independent.csv) · [Age schedules](../airwatch/freshness_cases.py) · [Replay](../airwatch/freshness_cases_study.py) · [Vote rules](../airwatch/independent_votes.py) · [Original optical screens](SCREEN_VOTES.md)

## Sensitivity to a hidden delay

Use the same 15 rendered KDAB moving-camera recordings, with measured detector times, 256 repeated draws each and 13 report opportunities per draw. The report is compared against the projected optical position at the reported epoch. Time error becomes a position error along the direction of travel. A negative discrepancy places the report behind the optical trajectory.

| Extra sustained age | Primary bias (m) | False direction at zero | Correct at −25 m | Correct at +25 m | Correct at +25 m with independent ages |
|---|---:|---:|---:|---:|---:|
| 0 ms | +0.95 | 0 | 2,577 | 2,982 | 2,977 |
| 100 ms | −3.19 | 0 | 3,038 | 1,868 | 2,973 |
| 250 ms | −9.41 | 22 | 3,290 | 307 | 2,970 |
| 500 ms | −19.81 | 926 | 3,298 | 0 | 2,949 |
| 750 ms | −30.25 | 2,881 | 3,298 | 0 | 2,930 |
| 1,000 ms | −40.73 | 3,291 | 3,298 | 0 | 2,893 |
| 1,500 ms | −61.80 | 3,298 | 3,298 | 0 | 2,825 |

A high count at −25 m is misleading when the same histories point backward without displacement. At 500 ms, a single late packet produced zero false directions, a seven-report ramp produced 299, intermittent extra age produced 486 and sustained extra age produced 926. The primary clock is especially vulnerable to correlated delays.

At 500 ms sustained, false directions were 329 in cold-front rain, 475 at midday and 122 at sunset, each out of 1,280 draws. The same underlying five passages recur across weather. The recordings differ in optical availability, error and measured completion. These results do not isolate a causal weather effect.

## Keep stale coordinates out of the vote

The sparse timing channel supplies an independent noisy age on 60% of packet opportunities. The earlier method substitutes a 0–1 s extra-age interval when that source is absent. A stress test beyond that interval exposed a failure. At 1.5 s sustained hidden age the method issued 305 false directions on zero-shift histories.

A new rule uses all otherwise eligible packet and camera pairs to check recent coverage. **Only a report with an independent time reading can cast or confirm a direction.** An untagged report contributes one presence bit. It cannot supply its coordinate or repeat the previous vote. Require three usable comparisons in five, a decisive current report and at least two agreeing independent-time votes in the latest three, with no intervening disagreement.

| Rule at 1.5 s hidden age | Histories with support | False at 0 m | False at +15 m | Correct at −25 m | Correct at +25 m |
|---|---:|---:|---:|---:|---:|
| Original sparse fallback | 3,315 | 305 | 294 | 3,009 | 2,011 |
| Require independent age even for coverage | 2,854 | 0 | 198 | 1,466 | 1,439 |
| Two independent votes in three | 3,284 | 0 | 275 | 1,996 | 2,052 |
| Two independent votes in four | 3,284 | 0 | 291 | 2,119 | 2,169 |
| Three independent votes in four | 3,284 | 0 | 93 | 1,005 | 1,014 |
| Two in three with 5 m extra allowance | 3,284 | 0 | 77 | 702 | 737 |

At 500 ms sustained the new two-in-three rule retained all 1,929 confirmations at −25 m and 2,140 of 2,142 at +25 m. At −40 m and +40 m it lost 249 and 253 confirmations respectively, as some untagged intervals previously supported those larger shifts. At 1.5 s it restored forward sensitivity compared with requiring an independent age for every coverage observation. The apparent reduction in negative confirmations relative to sparse fallback must be read alongside the fallback's false backward calls.

No zero-shift history produced a false direction under the new rule in these 25 schedules. Near the ±20 m threshold, false directions remain frequent and asymmetric. At +15 m the rule produced 247 under 500 ms sustained and 275 under 1.5 s. Extra padding suppresses some of them by losing many genuine detections. An independent age remains an **assumption** of this method. An auxiliary time source sharing the hidden delay cannot provide the same assurance. These trials do not identify a cause of discrepancies or establish operational performance. No live mode changed.

## Repeat and analyze

```powershell
python -B -m airwatch.freshness_cases_study Results/screen.sqlite Results/grid-fit.sqlite Results/freshness-cases.sqlite --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m airwatch.freshness_cases_report Results/freshness-cases.sqlite Results/freshness_cases.csv
python -B -m airwatch.independent_study Results/freshness-cases.sqlite Results/independent.sqlite Results/independent.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_freshness_cases airwatch.test_independent_votes
```

Both studies are local replays. The first preserves receipt times, old and missing image outcomes, detector timing, base age, noise, common draws and 15% packet loss from the [parent experiment](SCREEN_VOTES.md). It samples the same simulated path at the changed position epoch, including during acceleration. A single pulse affects the seventh receipt. Ramps increase in seven equal increments. Bursts start with probability 0.30 on each inactive opportunity and continue with probability 0.75 on each active one. Seed 480214 fixes this pattern across all peak delays and recordings. The seventh opportunity also starts the injected positional shift, if present. The controls test age and position separately. Ages can imply out-of-order position epochs. The sequence uses receipt order and does not discard a report solely for that reason. These are designed stress schedules, without a measured distribution of field latencies.

In both CSVs, count a history if it ever gives the indicated result in seven scored opportunities. Correct and wrong can overlap. Support includes unresolved decisions. Zero and ±15 m target the inside category. At ±25 and ±40 m the signed direction is the target. `early_correct` requires a correct confirmation by the third scored opportunity. `new_*` and `lost_*` compare with zero omitted latency at the same clock and shift in the first table, and against the sparse fallback at the same latency and shift in the second. The first table's error and width measures use all available post-change packet intervals before the shift. The midpoint minus the injected shift has the same error as this zero-shift midpoint. `covers` counts intervals containing the true shift. These intervals account for timing and omit other sources of uncertainty. They have no calibrated probability level.

The local version 1 archives retain the source and take keys, inputs, code hashes, seed settings, ages, nominal epochs, masks, local coordinates, interval endpoints and every packet vote and confirmation. Join by ID, age profile and peak milliseconds. The timeline arrays in the first archive are shared by draw. Decode with the [screen helpers](../airwatch/screen_study.py). Report arrays have shape (256,13), intervals (256,13,2), and votes (7,2,256,9). Times and metres use compressed little-endian float64, indices int16, status uint8 and votes int8. The second archive links to the first via its source hash. Repeated weather, windows and draws are dependent. Group by underlying passage for later analysis.
