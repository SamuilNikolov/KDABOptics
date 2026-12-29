# Gradual displacement in the 1 Hz stereo replay

**A gradual +25 m shift was confirmed in 1,855 of 3,840 simulated histories with sparse independent timing.** Clustering the same number of packet losses cut that to 1,668. A second timestamp carrying the same unreported 500 ms delay as the primary reduced it to one. Each count uses five KDAB passages under three skies and the same 256 error draws.

[All 3,648 aggregate rows](metrics/drift.csv) · [Model and scoring](../airwatch/drift.py) · [Archive builder](../airwatch/drift_study.py) · [Step comparison](DISTINCT_REPORTS.md) · [Earlier long analytical trials](DRIFT.md)

## A delayed position can hide forward movement

The representative case starts at the seventh of 13 opportunities. The applied along-axis displacement is +10, +20, +25, +25, +25, +25, +25 m. It crosses the inclusive 20 m threshold on the second affected opportunity, leaving six scored opportunities including the crossing. Confirm with two matching current votes in three opportunities, with no contradiction. The current packet must vote and three of the last five comparisons must be available.

| Position time at 500 ms hidden delay | +25 m confirmed | Within first three opportunities from crossing | Correct with no early or wrong confirmation | False direction at zero displacement |
|---|---:|---:|---:|---:|
| Independent every time | 2,809 | 1,839 | 2,265 | 0 |
| Independent with 40% missing in expectation | 1,855 | 881 | 1,732 | 0 |
| Shared stale time with the same gaps | 1 | 1 | 0 | 611 |
| Primary only | 0 | 0 | 0 | 926 |

With only primary timing the gradual +25 m case produced 2,834 confirmations at zero hidden delay, 246 at 250 ms and zero at 500 or 850 ms. At 850 ms, 600 histories even confirmed the **opposite** direction. Under this model a stale position is behind the moving aircraft and can offset a forward spatial error. An independent timestamp on every report kept the count between 2,783 and 2,825 across the four delays. No comparison establishes the cause of an inconsistency.

## Change the loss pattern and confirmation rule

For a missing independent time use the primary estimate and a 0–1 s hidden-age interval. Each end has an additional 70 ms allowance for combined position-time and camera-clock error. This choice remains fixed throughout. Sparse timing yielded 2,852, 1,984, 1,855 and 1,843 confirmations at 0, 250, 500 and 850 ms of extra age.

| Sparse, 500 ms, 10 m per opportunity | +25 m hit | −25 m hit | +40 m hit | False direction on +15 m plateau |
|---|---:|---:|---:|---:|
| Original losses | 1,855 | 1,589 | 2,899 | 237 |
| Same count in one burst | 1,668 | 1,448 | 2,619 | 199 |

A burst removed 388 forward +25 m hits and added 201. Histories without any decisive post-crossing response grew from 1,792 to 1,988. Fewer false directions can accompany fewer chances to decide. We keep the original 8,055 losses over 49,920 scheduled positions and relocate each history's losses to one contiguous block with a uniformly chosen valid start. This synthetic stress test changes which packets are lost and their distribution across slots.

Under original loss, consecutive agreements confirmed +25 m in 1,430 histories versus 1,855 with two in three and 813 with three in four. The +15 m plateau, which never crosses, produced 187, 237 and 69 false directions respectively. The median delays among successful +25 m cases were 2.06, 3.04 and 4.04 seconds. A later crossing has less time to be confirmed. At 5 m per opportunity two in three had only four post-crossing opportunities and 1,283 hits, with 809 in the first three.

## Experiment and analysis

Start at index five or six, counting from zero. Increase the applied shift by 5, 10 or 15 metres per scheduled opportunity up to ±15, ±25 or ±40 m. Include a zero-shift control. A lost packet still advances the ramp. The radio simulation recomputes the actual source position on the trajectory for each shifted epoch before adding correlated spatial noise and displacement. The camera and [measured delivery history](ROLLING_EVIDENCE.md) stay fixed. The optical comparison receives no crossover time or displacement. The study is offline.

```powershell
python -B -m airwatch.drift_study Results/rolling.sqlite Results/confirm.sqlite Results/drift.sqlite Results/drift.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_drift
```

Use a future UTC deadline. The original unchanged-position 500 ms controls with change at index six must reproduce all four clocks' packet histories and three confirmation rules. The local version 1 store has 1,216 conditions and 18,240 take-by-condition records, each preserving 256 paired draws. Join `histories` to the original `packets` by id and draw. Reuse receipt timestamps, errors, frame, speed and station. Recompute age and report position for the new start and delay. For burst loss use the new keep mask, including any previously lost opportunity with a valid camera fit. A 1 in either mask means kept. Both seeds and source hashes are in metadata.

`airwatch.drift_study.unpack(blob)` returns a 256 by 9 signed integer array for each packet or confirmed trace. Rows are ordered by draw from zero. Column zero corresponds to scheduled index four. Codes −1, 0, 1, 2, 3 mean behind, inside, ahead, unresolved, missing. Group uncertainty analysis by passage, with weather, timers and policies paired. The 14,008,320 method histories reuse the same imagery.

* `premature` counts any direction from the start until just before crossing, or through the end if there is no crossing. `inside_silent` counts histories with no decisive confirmation in that period.
* `hit` counts at least one correct direction from the crossing through the end. `opposite` and `inside_after` can overlap hits. `silent` has no decisive confirmation after crossing. Blanks indicate no crossing or no observed delay.
* `clean_hit` excludes early directions and any wrong post-crossing decision. `within3_clean` also requires a hit within the first three opportunities. Delay uses actual receipt times from the crossing opportunity plus the 50 ms decision allowance. Censored histories have no measured delay.
