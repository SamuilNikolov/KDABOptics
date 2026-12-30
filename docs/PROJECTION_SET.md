# Does the same warning hold for every optical candidate?

**In 3,074 of 3,490 comparable Guarded windows, the unshifted decision depended on which tied track represented the aircraft.** In the remaining 416 windows every candidate warned. None gave a quiet control on every candidate. A 25 m forward displacement brought 737 of the 3,074 disputed windows to unanimous warning. These transitions describe the set of possible comparisons. They do not identify the aircraft. A [fixed choice for each recording](PROJECTION_SELECTION.md) gives bounds on warnings when the same candidate must represent the aircraft throughout.

[Plan](PROJECTION_SET_PLAN.md) · [Aggregate data](metrics/projection_set.csv) · [Calculation](../airwatch/projection_set.py) · [Replay](../airwatch/projection_set_study.py) · [Tests](../airwatch/test_projection_set.py)

## How we matched the observations

The primary [camera selection](REPORT_PROJECTION.md) withheld an answer on 15 Guarded and five Silhouette ties. We kept each of the two or three leaders from the initial two seconds. We did not use the reported position to choose among them. For every subsequent 1 Hz receipt, we matched the estimated measurement time to the nearest available exposure on each track, retaining the 50 ms tolerance and receipt deadline. We kept a report only if all tracks supplied the same exposure. We kept the candidate list fixed even if a track disappeared.

| On the tied recordings only | Guarded | Silhouette |
|---|---:|---:|
| Candidates across recordings | 33 | 10 |
| Receipts matched on the track selected by [motion](PROJECTION_TIE_MOTION.md) | 12,622 | 3,898 |
| Another track missing | 845 | 612 |
| Nearest exposures differed | 78 | 106 |
| Same exposure on every track | 11,699 | 3,180 |
| Scheduled four-report windows | 4,320 | 1,440 |
| Usable with motion selection | 3,772 | 1,176 |
| Lost for lack of two common pairs | 282 | 214 |
| Usable on every track | 3,490 | 962 |
| Of those, changed report membership | 0 | 40 |

The same records were available in all five displacement conditions. On those records we recomputed each track's mean signed image residual and compared its norm with five. We preserved three possible outcomes in addition to missing evidence. The candidates could all warn, all remain quiet or disagree. A discrepancy with every candidate still depends on the camera calibration, report timing and presence of the intended aircraft among the leaders.

## What changes when the camera withholds an identity?

| Guarded on the same 3,490 windows | All quiet | Mixed | All warn | Mixed control to all warn |
|---|---:|---:|---:|---:|
| No offset | 0 | 3,074 | 416 | — |
| 25 m forward | 0 | 2,376 | 1,114 | 737 |
| 25 m behind | 2 | 2,591 | 897 | 555 |
| 25 m right | 0 | 4 | 3,486 | 3,074 |
| 25 m left | 0 | 229 | 3,261 | 2,857 |

Of the 416 unanimous control warnings, 377 remained unanimous for the forward shift. The other 39 became mixed. The 737 transitions in the opposite direction explain the total of 1,114. A rule requiring a unanimously quiet baseline would have no eligible control here. We excluded all ties from the primary warning counts.

On the exact same pairs the motion-selected track warned on 935 controls. Requiring unanimity removed 519. The single track produced 527 new forward warnings. All 527 were among the 737 mixed-to-unanimous transitions. The additional 210 occurred when the selected track already warned in the control. The change in baseline state explains how requiring every track to warn can increase this transition count. Treating it as a gain in aircraft detection would be misleading.

The leftward displacement illustrates the reverse effect. Of 2,555 new warnings on the selected track, 217 still had a quiet alternative. A further 519 controls warned on the selected track alone or with some other candidates and became unanimous after displacement. This gives 2,555 − 217 + 519 = 2,857 transitions.

For Silhouette, 266 controls were unanimous warnings and 696 were mixed. A forward shift produced 208 mixed-to-unanimous transitions and 158 new warnings on the selected track, with 157 in common. Of the original 222 new forward warnings using motion, 66 were lost to unavailable windows. Changing the contributing packets removed one and added three. Restricting the comparison can change the result before the extra tracks enter the decision.

## Sensitivity to individual passages

We counted the change relative to motion selection on the common pairs and gave unchanged windows zero change. The denominator includes all 15,840 scheduled windows per profile. For a shift the two rules have different baseline conditions as described above.

| Guarded change in percentage points | Pooled | Equal passage weights | Omit one passage | Omit one aircraft seed |
|---|---:|---:|---:|---:|
| Control warnings | −3.28 | −4.00 | −4.51 to −0.02 | −5.15 to −0.02 |
| Forward transitions | +1.33 | +1.62 | +0.01 to +1.82 | +0.01 to +2.08 |
| Rearward transitions | +0.86 | +1.06 | −0.03 to +1.21 | −0.03 to +1.39 |
| Rightward transitions | +3.28 | +4.00 | +0.02 to +4.51 | +0.02 to +5.15 |
| Leftward transitions | +1.91 | +2.33 | −1.87 to +3.59 | −1.57 to +4.11 |

Only two passages contributed any change to the forward count on matched pairs. Omitting one nearly eliminated the difference. All nine passages share motion with detector development. The controls and displaced copies reuse the same images and simulated report errors. The evidence supports keeping ambiguous associations visible in the rooftop protocol. It cannot provide a field false-alarm rate or establish what caused a warning.

## Verification

```powershell
python -B -m unittest airwatch.test_projection_set
python -B -m airwatch.projection_set_study Results/tie-motion.sqlite Results/report-projection.sqlite Results/single-schedule.sqlite Results/vectors.sqlite Results/pixel-clock.sqlite Results/single/complete.local.json Results/set.sqlite Results/projection_set.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

Supply the linked private inputs and fresh outputs. The replay verifies the [single-camera schedule](SINGLE_SCHEDULE.md), the original comparisons and the motion-selected measurements. It retains every candidate's points, associations, missing reasons, residual vectors and classifications, plus the common mask and set outcome. The motion winner enters only after scoring all alternatives.

An independent reconstruction used the raw frames, integer exposure search, direct projection, squared scores and set operations. It checked 52,494 frame outputs, 47,667 candidate observations, 177,120 individual and 158,400 collective decisions including missing entries, and all 3,660 fields across 60 summary rows. The maximum absolute residual difference was below 0.000000001 scaled units.

In the table of aggregates, `motion` uses each selected track's original packets, `matched` uses that track on common packets, and `set` requires all tracks to warn. The control row counts warnings. Displaced rows count transitions from a quiet selected track or a set with at least one quiet track. `set_loss` and `set_gain` compare events on matched packets. The unprefixed omission ranges compare those same outcomes and `full_` also includes the change of support. `total_usable` includes mixed outcomes. `total_event` combines unchanged strict selections with the separate set criterion for ties. The `all` rows include the five settings.
