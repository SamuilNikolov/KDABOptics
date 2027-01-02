# Which comparisons disappeared?

**Tied optical tracks accounted for 4,320 of 4,738 unsupported Guarded control windows (91.2%).** Only nine windows failed at the recorded-exposure stage. At 100 m of simulated lateral displacement a different limit dominated the additional losses. Enough projected reports left the camera image to remove 3,208 previously usable windows to the right or 4,677 to the left.

[Audit plan](PROJECTION_SUPPORT_PLAN.md) · [All 264 groups](metrics/projection_support.csv) · [Calculation](../airwatch/projection_support.py) · [Archive builder](../airwatch/projection_support_study.py) · [supplementary availability plot](PAPER_EVIDENCE.md#supplementary-plot-of-availability)

## Missing evidence under the unchanged control

The fixed camera checks a window when at least two of four scheduled reports have a matched optical observation and an in-image projection. Each window is counted once, at the first step leaving fewer than two possible comparisons. For example, with two lost packets and one missing observation, the window fails at the optical step. Individual report counts instead classify each scheduled report separately. The accounting order prioritizes lock status over loss. It does not estimate an independent effect for each failure mode.

| First unmet requirement or outcome | Guarded reports | Guarded windows | Silhouette reports | Silhouette windows |
|---|---:|---:|---:|---:|
| Empty prefix | 0 | 0 | 10,368 | 2,592 |
| Short prefix | 0 | 0 | 1,152 | 288 |
| Tied prefix | 17,280 | 4,320 | 5,760 | 1,440 |
| Report lost after lock | 7,388 | 205 | 7,324 | 193 |
| Estimated time missing or before lock | 0 | 0 | 0 | 0 |
| No eligible recorded exposure | 130 | 9 | 175 | 13 |
| Eligible exposure but no selected track in tolerance | 739 | 204 | 472 | 119 |
| Matched report projected outside image | 0 | 0 | 0 | 0 |
| Usable | 37,823 | 11,102 | 38,109 | 11,195 |
| **Scheduled** | **63,360** | **15,840** | **63,360** | **15,840** |

The 15 tied Guarded prefixes each remove all 96 packet schedules and three windows per schedule. A missing selected track can reflect a gap, a changed track identifier or a physical absence. This analysis uses recorded exposure availability, independent optical selection and report projection. It uses no simulator identity test to infer which explanation is correct.

## Visible under one displacement, missing under another

Use Guarded with shared timing and the original fixed threshold. The first three count columns partition the same 11,102 usable control windows in every row. Each new warning requires an identical set of reports and a previously quiet control. The last column counts passages with no remaining usable window across their recordings and schedules.

| Reported shift | Same packets | Different packets, still usable | Lost comparison | New warnings on same packets | Entirely lost passages / 9 |
|---|---:|---:|---:|---:|---:|
| 25 m forward | 11,102 | 0 | 0 | 920 | 0 |
| 100 m forward | 11,102 | 0 | 0 | 7,047 | 0 |
| 25 m right | 11,102 | 0 | 0 | 10,346 | 0 |
| 60 m right | 10,032 | 710 | 360 | 9,438 | 0 |
| 100 m right | 6,287 | 1,607 | 3,208 | 5,973 | 0 |
| 25 m left | 11,102 | 0 | 0 | 10,346 | 0 |
| 60 m left | 9,886 | 564 | 652 | 9,259 | 0 |
| 100 m left | 5,244 | 1,181 | 4,677 | 5,004 | 3 |

At 100 m rightward, **all 7,894 usable shifted windows warned**. Of these, 1,607 used a different subset of packets, 314 already warned with the same packets and 5,973 were new warnings on matching packets. That last count represents 37.7% of all 15,840 scheduled windows. At 100 m leftward it was 31.6%. At both signs all nine passages lost some evidence. Equal passage weighting reduced overall coverage at 100 m to 41.4% rightward and 31.0% leftward.

The drop in matched warnings at large lateral shifts follows from the camera field of view under this geometry. The projected point leaving the active sensor cannot establish that the real aircraft has left the image. Treating every such event as an alarm would change the experiment. No warning rule changed.

## Reproduce

```powershell
python -B -m unittest airwatch.test_projection_support airwatch.test_projection_support_figure
python -B -m airwatch.projection_support_study Results/report-projection.sqlite Results/pixel-clock.sqlite Results/projection-support.sqlite Results/projection_support.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

Replay requires the two original private archives, fresh destinations and a future UTC cutoff. The local screen table preserves the first unmet requirement before projection for each draw and report. Apply the parent outside-image mask only to otherwise usable pairs. The checks table contains final window codes and warnings. The common key is the parent view, clock, axis and shift.

In the public CSV, `lost` and `recovered` count transitions from usable to unsupported or the reverse. `changed_mask` and `same_mask` split jointly supported comparisons. `continued` counts windows warning in both conditions with the same mask. `new_warnings` counts previously quiet windows that warn with unchanged report inclusion. Each set of nine passages shares five aircraft seeds. The audit independently reconstructed 440 clock and exposure joins, 16,727,040 report classifications and 4,181,760 window classifications across all treatments, then checked every aggregate against the parent counts and masks.
