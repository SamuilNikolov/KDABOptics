# How often did a replay give both a warning and the correct direction?

Of 5,280 simulated replays per shift, **691 (13.09%) for a forward shift and 2,401 (45.47%) for a rightward shift** gave a warning and a correct sign at the first warned window. Conditional on a warning the fractions were 62.93% and 62.54%. The two shifts triggered warnings in quite different numbers of replays. The second comparison excludes replays without a warning and uses a different sample for each shift.

[Plan](PROJECTION_VECTOR_SCHEDULE_PLAN.md) · [Decision frequencies](metrics/projection_vector_schedule.csv) · [Passage totals](metrics/projection_vector_schedule_groups.csv) · [Public calculation](../airwatch/projection_vector_schedule.py) · [Archive calculation](../airwatch/projection_vector_schedule_study.py)

## What the camera and reports supplied

Each replay paired a recording with a history of 12 scheduled receipts at 1 Hz. The 55 recordings cover nine simulated development passages. We used the original Guarded track selected from the first two seconds of imagery, with a fixed correction for report age estimated from other aircraft. The control retained timing error, report error and losses. We added a constant 25 m forward or rightward shift to separate copies of the reports.

We made decisions on disjoint windows ending at 6, 10 and 14 s. A warning required at least two valid pairs and a scaled norm of at least five. At the first such warning in each stream we fitted a constant horizontal displacement to all valid pairs through that window. The estimate used neither the control nor the other displaced stream. We scored the sign afterward by testing for a strictly positive dot product with the imposed shift. Every fit at a first warning had rank two. Sign alone gives no error bound in meters.

| Outcome per replay | Forward | Rightward |
|---|---:|---:|
| No usable window | 1,441 | 1,441 |
| At least one usable window, no warning | 2,741 | 0 |
| First warning, fit unavailable | 0 | 0 |
| First warning, incorrect sign | 407 | 1,438 |
| First warning, correct sign | 691 | 2,401 |
| Total | 5,280 | 5,280 |

There were 1,098 forward and 3,839 rightward warnings at the encounter level. Among 3,445 complete encounters, 647 of 941 forward and 2,200 of 3,445 rightward warnings had the correct sign. Among 394 partially observed encounters the counts were 44 of 157 and 201 of 394. Of the 1,441 replays with no usable window, 1,440 had no pair and one had two pairs in different windows.

## Denominators and passage sensitivity

The difference in each row is rightward minus forward in percentage points, computed before rounding. Parentheses give the range after omitting one passage at a time. Repeated histories share recordings and trajectories. These ranges describe sensitivity on the development passages.

| Correct sign at first warning | Forward (%) | Rightward (%) | Difference (points) |
|---|---:|---:|---:|
| Per scheduled replay | 13.09 (10.71 to 15.76) | 45.47 (39.24 to 48.69) | +32.39 (+23.47 to +35.62) |
| Per replay with a warning | 62.93 (58.74 to 69.07) | 62.54 (58.87 to 65.16) | −0.39 (−5.13 to +3.75) |

Removing a single passage could reverse the difference among warned replays. The ordering per scheduled replay persisted under every omission.

## When did the unshifted control warn?

The original reports gave 602 warnings in 5,280 encounters, including 128 in partial encounters. Some displaced streams already had a warning in the control at or before their first warning. The table counts only displaced streams that warned. The control enters this comparison after the fitted signs are fixed.

| First control warning | Forward warned | Forward correct | Rightward warned | Rightward correct |
|---|---:|---:|---:|---:|
| Earlier window | 8 | 5 | 0 | 0 |
| Same window | 470 | 193 | 250 | 104 |
| Later window | 93 | 68 | 352 | 229 |
| No observed control warning | 527 | 425 | 3,237 | 2,068 |

Requiring a displaced warning before any observed control warning left 620 forward and 3,589 rightward trials. The fit had the correct sign in 493 and 2,297, respectively. These counts include controls that remained quiet on the available observations. An observer of one stream cannot determine whether its unshifted counterpart would have warned.

## Why the paired sign comparison differs

Both shifts warned in 1,098 of the same replays. Each shift used its own first warning. The last four columns partition each sample according to which estimates had a correct sign.

| Coverage and control | Both warned | Both correct | Forward only | Rightward only | Neither correct |
|---|---:|---:|---:|---:|---:|
| Complete, quiet | 498 | 207 | 195 | 79 | 17 |
| Complete, warned | 443 | 129 | 116 | 156 | 42 |
| Partial, quiet where observed | 29 | 16 | 7 | 6 | 0 |
| Partial, warned | 128 | 17 | 4 | 3 | 104 |
| Total | 1,098 | 369 | 322 | 244 | 163 |

Requiring both shifts to warn gave 691 correct forward signs and 613 correct rightward signs. The 2,741 replays with only a rightward warning contributed another 1,788 correct rightward signs. Further requiring three usable windows and a quiet control recovers the [previously reported 498 encounters](PROJECTION_VECTOR_FIRST.md), with 402 forward and 286 rightward signs correct. This latter selection depends on the entire control and two copies of the reports. It can only be made retrospectively.

## How isolated pairs affected the fit

An earlier window with one pair could not trigger a warning. A later fit could still use the pair. This occurred before 39 forward and 65 rightward first warnings. Omitting these pairs changed ten forward signs from correct to incorrect and none in the other direction. It changed 21 rightward signs from correct to incorrect and one in the other direction. The correct counts fell to 681 and 2,381. Neither the warning decisions nor their times changed.

## Reproduction

The first three columns of the [frequency table](metrics/projection_vector_schedule.csv) record the states of the three windows for the control and each displaced stream. X denotes no pair, S a single pair, Q a quiet decision and W a warning. Each sign column gives the result first with and then without isolated pairs. C means correct, I incorrect, U unavailable and two dashes indicate no warning. The accompanying passage totals omit identifiers.

    python -B -S -m airwatch.projection_vector_schedule
    python -B -S -m unittest airwatch.test_projection_vector_schedule

The public checks reconcile window support, warning transitions, the published [encounter distribution](PROJECTION_ENCOUNTER.md) and the paired signs. With NumPy and the same four private databases as in the [first-warning comparison](PROJECTION_VECTOR_FIRST.md#reproduction), run the archive calculation to compare every cell. An independent calculation using only the control distances, bearing equations, simulated course and original window decisions reproduced all 141 frequencies and nine passage totals.

    python -B -m airwatch.projection_vector_schedule_study PATH_TO_ARCHIVES
    python -B -m unittest airwatch.test_projection_vector_schedule_study

This is a replay with fixed calibration, no processing delay and known shifts for scoring. The nine simulated passages shared motion with detector development. The results cannot establish performance in field operation or attribute a warning to spoofing.
