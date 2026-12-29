# What the operator would see before a warning disappears

A single late position can cause a transient warning that a final average conceals. With 500 ms extra age on the first packet only, **194 simulated sequences warned at least once and just 18 were still warning at the last usable report**. Requiring two measurements that each supported a 20 m discrepancy removed all 194 warnings on these zero-shift controls. It also missed some real shifts.

[All trials](metrics/vector_confirm.csv) · [Sequential rules](../airwatch/vector_confirm.py) · [Scoring](../airwatch/vector_confirm_study.py) · [Timing inputs](TARGET_AGE.md)

## Four opportunities at 1 Hz

Use the same KDAB analytical turn geometry, calibration from other aircraft and noisy secondary age readings as the [target-age experiment](TARGET_AGE.md). When no secondary reading arrives, the following table falls back to the common calibration. The first two warning columns refer to zero displacement. The final two refer to a rotating +25 m displacement with the corresponding change in velocity. A reversal is a warning in the opposite half-plane.

| Hidden age | Rule | Supported / 960 | Ever warned | Warning at end | Correct side at end | Reversed at end |
|---|---|---:|---:|---:|---:|---:|
| First packet only | Mean from one | 768 | 194 | 18 | 509 | 0 |
| First packet only | Mean from two | 750 | 48 | 18 | 492 | 0 |
| First packet only | Two projections ≥15 m | 750 | 2 | 2 | 488 | 0 |
| First packet only | Two projections ≥20 m | 750 | 0 | 0 | 476 | 0 |
| Persistent 500 ms | Mean from one | 768 | 269 | 136 | 246 | 19 |
| Persistent 500 ms | Mean from two | 750 | 174 | 132 | 235 | 19 |
| Persistent 500 ms | Two projections ≥20 m | 750 | 131 | 114 | 217 | 17 |
| Persistent 500 ms | Three projections ≥20 m | 642 | 54 | 53 | 133 | 9 |

Two 20 m projections cost 33 correct final warnings in the first-packet case. Seventeen were due to lost support and 16 due to the stronger test. In the persistent case, repeated wrong times can provide repeated evidence for a false displacement. The stronger rule still issued 114 false final warnings.

Requiring independent age readings under persistent delay left 702 supported sequences and one false final warning. Requiring two such packets before using the mean left 498 and zero false warnings. Correct forward detections fell from 586 to 422. All 164 lost detections came from lost coverage. The same timing and optical errors recur within each geometry. The 960 scheduled combinations are not independent flights.

## Sequential rule

At each **new** usable report compute the mean east and north residual so far. Warn only at a mean length of at least 20 m. For projection rules, also count distinct residuals whose dot product with the current mean direction reaches the stated threshold. A single large residual cannot meet a two-report requirement alone. A missing report never votes. An entry can later clear or reverse as new information arrives. The last result is at the last usable report, which may precede the fourth opportunity.

This is an ordered replay. It does not include detector wall time or prove live delivery. The shifted position and direction labels enter scoring only. The first warning in the sequence is scored against the mean displacement over the reports available then. A withdrawn warning is one that occurred earlier but is absent at the last usable report.

## Reproduce

```powershell
python -B -m airwatch.vector_confirm_study Results/target-age.sqlite Results/vector-confirm.sqlite Results/vector_confirm.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_vector_confirm
```

The v1 archive joins 1,920 prefix trajectories to 11,520 rule responses. The [turn decoder](../airwatch/turn_study.py) reads (96,4,2) float64 vectors in metres and (96,4) uint8 counts, support and decision status. Use the hashed parent for the specific cause of each missing observation. The CSV compares each method against its own one-report minimum. Event means any warning on the zero-shift control or a correctly signed warning on the shifted case. Ever counts all warning directions. By-two and by-three count first events through the indicated scheduled opportunity. A wrong first direction does not become a correct first event on later recovery.
