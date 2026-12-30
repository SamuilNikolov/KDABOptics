# How often does a complete encounter warn?

**Of 3,445 unchanged replays with all three blocks usable, 474 warned at least once (13.76%).** The 6.81% warning fraction among individual usable blocks answers a different question. Taken together, these measurements show why a field trial needs to report both flight encounters and the opportunities to observe them.

[Plan](PROJECTION_ENCOUNTER_PLAN.md) · [Results](metrics/projection_encounter.csv) · [Calculation](../airwatch/projection_encounter.py) · [Replay](../airwatch/projection_encounter_study.py) · [Tests](../airwatch/test_projection_encounter.py)

## What is one encounter?

The [primary simulation](REPORT_PROJECTION.md) provides 55 optical recordings. Each is paired with 96 histories of twelve scheduled 1 Hz receipts. We count each recording and history combination once. These 5,280 encounter replays reuse only nine passages. Each replay has three disjoint four-receipt blocks. We kept the original fixed norm threshold of five and the same requirement of at least two usable report and image pairs per block. The [rolling onset study](PROJECTION_ONSET.md) uses overlapping windows and a different time origin.

## Unchanged reports

Guarded with shared timing gave the following distribution. A control contains simulated report and timing errors even when no displacement is added.

| Usable blocks | No observed warning | One warning | Two warnings | Three warnings | Total |
|---|---:|---:|---:|---:|---:|
| 0 | 1,441 | — | — | — | 1,441 |
| 1 | 17 | 4 | — | — | 21 |
| 2 | 249 | 34 | 90 | — | 373 |
| 3 | 2,971 | 412 | 60 | 2 | 3,445 |

The 756 warnings among 11,102 usable blocks occurred in 602 distinct replays. In 394 partially observed replays, 128 warned (32.49%). This exceeded the 13.76% observed in complete replays, despite fewer opportunities to warn. Completeness selected a different group of observations. The [follow-up comparison](PROJECTION_COMPLETENESS.md) measured how one recording affected this difference.

Only 2,971 replays had three verified quiet blocks. Among the others, 602 had a warning and 1,707 had no observed warning and at least one unavailable block. If the unavailable outcomes could be filled while retaining every observed outcome, between 602 and 2,309 of 5,280 replays could warn (11.40–43.73%). These are logical bounds. There is no assumption that a missed aircraft would have yielded a meaningful score or that missing blocks resemble observed ones.

## Why a new warning in a block can disappear at encounter level

A 25 m forward change triggered 920 new block warnings in 701 replays. In 174 of those replays the unchanged stream also warned in a different matched block, either earlier or later. That leaves 527 replays changing from quiet to warned on the observable matched blocks. In 29 the matched evidence was incomplete. With three complete blocks the total fell to **498 new encounter warnings**. A further 31 complete replays changed from warned to quiet.

A matched block requires exactly the same contributing reports in both streams. The complete comparison requires three such blocks. Every row below uses 5,280 scheduled replays.

| Displacement | At least one observed warning | Fully matched | Fully matched, quiet control | New encounter warning with complete matching |
|---|---:|---:|---:|---:|
| 25 m ahead | 1,098 | 3,445 | 2,971 | 498 |
| 25 m behind | 1,030 | 3,445 | 2,971 | 433 |
| 25 m right | 3,839 | 3,445 | 2,971 | 2,971 |
| 25 m left | 3,839 | 3,445 | 2,971 | 2,971 |
| 100 m right | 3,779 | 307 | 287 | 287 |
| 100 m left | 2,601 | 171 | 147 | 147 |

For the 25 m comparison, all 2,971 complete quiet controls were common to both directions. The rightward shift introduced 2,473 additional encounter warnings compared with forward and lost none. The difference was 83.24 percentage points on those quiet controls and 46.84 points on the scheduled denominator. All nine passages favored the rightward change. Weighting each passage equally gave 37.47 points. Omitting one passage gave 30.44–42.02 points and omitting one aircraft seed gave 22.74–45.22 points.

At 100 m right, all 287 eligible quiet replays warned. This amounts to only 5.44% of the full schedule. In many replays at least one block lost evidence or changed report membership. The 3,779 observed warnings include such cases. They cannot establish a change caused by displacement on a complete matched history.

## Reproduction

```powershell
python -B -m unittest airwatch.test_projection_encounter
python -B -m airwatch.projection_encounter_study Results/report-projection.sqlite Results/encounters.sqlite Results/projection_encounter.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The replay uses the original private camera archive and fresh output paths. It preserves the three chronological masks and block codes per history. Zero represents unavailability, one quiet and two warning. Independent verification reconstructed the histories from the original masks and previously archived fixed-threshold decisions. All 4,181,760 block codes, paired transitions, omission ranges and 264 aggregate rows agreed.

The public columns beginning with `blocks_` reproduce the original window totals. The fields beginning with `matched_` count histories on the intersection of corresponding blocks, which can be partial. A matched transition can coexist with a warning outside that intersection. Only fields beginning with `full_` require three matched blocks. Columns beginning with `vs_forward_` contrast each displaced case with 25 m forward. The [rooftop protocol](ROOFTOP_VALIDATION.md) calls for retaining missing encounters and grouping repeated measurements by flight and session. The simulated replays supply no field false-alarm probability.
