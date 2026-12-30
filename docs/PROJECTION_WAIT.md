# Does observing the aircraft for two more seconds resolve the tie?

**None of the 15 Guarded ties resolved.** Silhouette resolved two of five ties. Of the 513 additional windows, 323 warned without any injected displacement. One of the two recordings accounted for 256 of those warnings. The original two-second selection remains the primary rule.

[Plan](PROJECTION_WAIT_PLAN.md) · [Results](metrics/projection_wait.csv) · [Selection and scoring](../airwatch/projection_wait.py) · [Replay](../airwatch/projection_wait_study.py) · [Tests](../airwatch/test_projection_wait.py)

## What the camera could use at the decision time

The [initial selection study](PROJECTION_ACQUISITION.md) found that many forward warnings in an analytical calculation occurred on passages with no selected optical track. Here we used the archived optical detections themselves. We counted appearances in the first 60 exposure slots. The original rule required 15 appearances and a strict lead. Only on a tie did we count again over the first 120 slots, requiring 30 appearances and a strict lead. We kept the original accepted tracks, empty intervals and short tracks unchanged.

The second count delayed selection by 60 slots at 30 Hz. A newly selected track could contribute only from 4 s onward. Both the requested image time and the actual exposure had to meet this limit. We kept the original arrival sequence, shared report-age estimate, 50 ms tolerance, 1 Hz schedule, four-receipt windows and threshold of five. We used no reported position or reference trajectory for selection. All comparisons refer to simulated passages with motion shared with detector development.

## The two additional Silhouette recordings

| Quantity | Sunset | Layered clouds | Combined |
|---|---:|---:|---:|
| Additional usable windows | 256 | 257 | 513 |
| Control warnings | 256 | 67 | 323 |
| Quiet controls | 0 | 190 | 190 |
| New warnings, 25 m forward | 0 | 81 | 81 |
| New warnings, 25 m behind | 0 | 95 | 95 |
| New warnings, 25 m right | 0 | 190 | 190 |
| Complete encounter replays | 64 | 66 | 130 |
| Complete with quiet control throughout | 0 | 27 | 27 |
| Distinct contributing exposures | 86 | 80 | 166 |
| Exposures with a distant anchor | 86 | 0 | 86 |

At sunset the measured anchor lay at least half the measured box width or 8 pixels from the intended projected origin, whichever was greater, on every contributing exposure. All 256 unshifted windows warned. The conditional response to displacement given a quiet control is undefined there. The proximity diagnostic was applied after scoring. It cannot establish the identity of the selected object.

Under layered clouds all 80 contributing exposures passed the proximity check, but 67 of 257 control windows warned. Of 27 additional complete encounters with quiet controls, 22 warned for a 25 m forward shift and all 27 for a 25 m rightward shift.

The [planned analytical calculation](PROJECTION_ACQUISITION.md) warned on 87 of the same 513 unshifted windows, with 85 in common with the measured warnings. A 25 m forward shift introduced 122 analytical warnings and 81 measured warnings, of which 73 coincided. The analytical comparison uses exact image points and its own eligible receipts on the same scheduled windows. These differences therefore include changes in timing and packet membership.

## Effect on the experiment as a whole

Guarded retained 11,102 usable windows, 756 unshifted warnings and 920 new forward warnings. Silhouette coverage increased from 11,195 to 11,708 of 15,840 scheduled windows. In the first four-receipt block the extension recovered 132 comparisons. The next two blocks added 191 and 190. Silhouette control warnings rose from 1,762 to 2,085 and new forward warnings from 791 to 872.

| Silhouette change in percentage points per scheduled window | Pooled | Equal passage weights | Omit one passage | Omit one aircraft seed |
|---|---:|---:|---:|---:|
| Usable | +3.24 | +3.96 | +2.22 to +4.45 | +2.23 to +5.09 |
| Unshifted warning | +2.04 | +2.49 | +0.58 to +2.80 | +0.58 to +3.20 |
| New forward warning | +0.51 | +0.63 | 0 to +0.70 | 0 to +0.80 |

Only two passages contributed any change. Removing one eliminated every additional forward warning. These are descriptive ranges. An extra two seconds did not resolve the failures of the primary profile. For the other profile, a strict lead by itself gave insufficient assurance that the image measurement followed the intended position.

## Verification

```powershell
python -B -m unittest airwatch.test_projection_wait
python -B -m airwatch.projection_wait_study Results/report-projection.sqlite Results/single-schedule.sqlite Results/vectors.sqlite Results/pixel-clock.sqlite Results/acquisition.sqlite Results/single/complete.local.json Results/wait.sqlite Results/projection_wait.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

Supply the five private databases, the completion record in the [standalone camera A archive](SINGLE_SCHEDULE.md) with its manifest and checkpoints, and fresh destinations. The replay verifies the common frame schedule, prefixes, original points, selected exposures, masks, residuals and decisions. The new archive retains the second selection, points, masks, matched times, reasons and diagnostics, linked to the original traces and report schedules.

An independent reconstruction used appearance sets, a separate nearest-exposure search, direct pinhole projection and squared scores. It checked the 52,494 frame outputs, 33,103 retained points, 158,400 window decisions including unavailable entries, and all 3,600 fields in 60 aggregate rows. The largest absolute difference in a finite residual component was below 0.000000001.

The `all` rows include the five setting rows. The `event` columns count control warnings on unshifted rows and newly triggered warnings on displaced rows. `extra_pairs` counts contributing report and image pairs with repetition, while `extra_distinct` counts exposures once within each recording. `flagged` counts additional windows containing a distant anchor. `analytical_on_extra` and `common_event` compare events on the additional scheduled windows with the planned analytical calculation. For displaced rows, `extra_complete_eligible` requires quiet controls throughout the complete encounter.
