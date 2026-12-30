# A separate timing offset for each report changed few four-second responses

**For a 25 m forward step, 229 histories met the four-second deadline for every common offset within ±25 ms. Allowing a different offset for each report reduced this to 228.** For the rightward step, 3,363 became 3,361. The same change reduced unshifted warnings that persisted by the deadline from 183 to 182. These results concern the timing choices in the simulated 30 Hz recordings, with a fixed 1 Hz report schedule.

[Analysis plan](PROJECTION_ONSET_JITTER_PLAN.md) · [40 aggregate rows](metrics/projection_onset_jitter.csv) · [Rolling calculation](../airwatch/projection_onset_jitter.py) · [Archive replay](../airwatch/projection_onset_jitter_study.py) · [Tests](../airwatch/test_projection_onset_jitter.py)

## What changes in the comparison?

The [original first-warning analysis](PROJECTION_ONSET.md) uses overlapping four-receipt windows. The [common-offset analysis](PROJECTION_ONSET_INTERVAL.md) applied one timing error across the entire history. Here the offset can differ by report, but each report keeps the same exposure whenever it recurs. We applied the same choice to the control and the shifted position. This experiment uses ±25 ms in both comparisons. It excludes the separate wider interval for additional unreported age.

| Guarded, shared correction | Every common offset by 4 s | Every report-specific choice by 4 s | Some common offset by 4 s | Some report-specific choice by 4 s | Every report-specific choice by 8 s |
|---|---:|---:|---:|---:|---:|
| Unchanged | 183 | 182 | 200 | 200 | 406 |
| Forward step | 229 | 228 | 299 | 301 | 570 |
| Rightward step | 3,363 | 3,361 | 3,396 | 3,396 | 3,427 |
| Forward ramp | 41 | 41 | 68 | 68 | 360 |
| Rightward ramp | 1,003 | 1,002 | 1,082 | 1,085 | 3,222 |

All 5,280 histories remain in each denominator. Each shifted response requires a quiet supported baseline and a first shifted warning before a control warning, with matching report membership at that decision. The unchanged row counts its own first warning after a quiet baseline. After six seconds the ramp reaches the same +25 m as the step. Deadlines are measured at receipt and omit processing time.

Eight of the 228 persistent forward step responses and 161 of the 3,361 rightward responses did not always occur at the same first receipt. Changing the permissible timing errors can enlarge the set of possible first times even when every choice meets the deadline. Counts of histories with variable first times can also fall when a history loses persistence.

Giving the nine passages equal weight, the forward and rightward persistent responses represented 5.21% and 56.85% of scheduled histories at four seconds. Omitting a passage gave 4.22–5.86% and 52.03–62.24%. Omitting an aircraft seed gave 3.39–6.61% and 46.16–63.60%. Replaying positions sampled 100 ms earlier with the same estimated ages yielded 184 persistent forward and 3,363 persistent rightward responses. Each condition reuses the same development recordings. The counts do not measure performance on new flights or imply a probability distribution over timing errors.

## Maintaining consistency across overlapping windows

A report can select up to three distinct outcomes on this panel, including a missing exposure when applicable. We scored each valid combination of four choices using the [fixed norm threshold](REPORT_PROJECTION.md). After the opening window, every active history has a quiet baseline and neither stream has warned. Once the first warning occurs, the verdict for that history cannot change. A control warning first or at the same receipt disqualifies the shifted event, as does a different report mask at the first shifted warning.

To advance one second, keep the last three choices of each active history and append each feasible choice for the incoming report. Histories with the same three choices and no prior warning have the same possible continuations. At most 27 such combinations need to be retained per treatment and history. A missed baseline, disqualified first response or path still waiting at the deadline rules out persistence. We store all reachable first receipts and the possibility of missing each deadline.

For example, one exposure of the fourth report could lead to a warning only at the first update, while the other leads to a warning only at the second. Both paths give a warning by the second update. Minimizing each window independently could incorrectly combine the two quiet decisions. The unit tests include this example and direct enumeration of complete paths on small schedules.

## Reproduction

```powershell
python -B -m unittest airwatch.test_projection_onset_jitter
python -B -m airwatch.projection_onset_jitter_study Results/projection-interval.sqlite Results/pixel-clock.sqlite Results/report-projection.sqlite Results/projection-onset-interval.sqlite Results/projection-onset-jitter.sqlite Results/projection_onset_jitter.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The replay requires the private inputs, compatible source versions, unused output paths and a future UTC cutoff. It verifies all common-offset masks and decisions and that the common outcomes remain possible. A separate calculation used seeded histories, direct projection and a backward recursion over possible first receipts. It checked 19,941,150 four-report choices across treatments and all 1,880 aggregate fields. These computations add no new flights.

In the CSV, `all` and `any` refer to the intersection and union of events over permitted choices. `lost` counts lost guarantees and `gained` counts newly possible responses. `moved` requires persistence with more than one first receipt. `newly_moved` counts histories newly meeting that definition. `added_time` counts any history gaining at least one possible first receipt. Omission statistics use scheduled denominators.
