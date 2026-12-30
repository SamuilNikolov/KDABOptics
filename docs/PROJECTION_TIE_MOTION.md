# Can image motion distinguish candidates that appear together?

**The track with the largest image displacement was near the intended aircraft in 11 of the 15 Guarded ties.** The four other selections were different renderings of one passage. They contributed 652 of the 941 additional warnings on unshifted reports. The primary comparison still requires a strict lead in the number of appearances.

[Plan](PROJECTION_TIE_MOTION_PLAN.md) · [Aggregate data](metrics/projection_tie_motion.csv) · [Selection](../airwatch/projection_tie_motion.py) · [Replay](../airwatch/projection_tie_motion_study.py) · [Tests](../airwatch/test_projection_tie_motion.py)

## What was available before the first comparison

The [appearance audit](PROJECTION_PREFIX.md) identified two or three leading tracks on the same exposures. We used the first 60 exposure slots of the fixed camera and required at least 15 shared appearances. For each leader we measured the distance between the coordinate-wise median anchors on the first and last five shared exposures, then multiplied by 1,000 and divided by focal length in pixels. We required a lead of one scaled unit. Using a strict maximum without this margin produced the same selections, masks, residuals and decisions throughout.

Only a tie in the original appearance count could change a selection. The calculation used no aircraft label, trajectory or report. Subsequent comparisons began at slot 60. We retained the shared report-age estimate, 1 Hz input, 50 ms tolerance and norm threshold of five. Each 4 s window required at least two usable comparisons. A new warning required a quiet unshifted result on the same reports and exposures.

## Results on the additional recordings

| Quantity | Guarded | Silhouette |
|---|---:|---:|
| Additional selections | 15 | 5 |
| Distinct contributing passages | 6 | 3 |
| Selected tracks near the reference during acquisition | 11 | 3 |
| Distinct contributing exposures | 1,343 | 391 |
| Exposures with a distant anchor | 192 | 94 |
| Usable windows added | 3,772 | 1,176 |
| Unshifted warnings | 941 | 469 |
| Unshifted warnings with at least one distant anchor | 652 | 326 |
| Quiet controls | 2,831 | 707 |
| New warnings, 25 m behind | 424 | 163 |
| New warnings, 25 m forward | 533 | 222 |
| New warnings, 25 m to either side, per direction | 2,831 | 707 |
| Additional complete encounter replays | 1,008 | 274 |
| Complete with quiet controls throughout | 766 | 159 |
| Of those, at least one new forward warning | 288 | 103 |

For the proximity diagnostic we required the anchor to lie strictly within the larger of 8 pixels and half the measured box width of the projected aircraft origin on at least 8 of the last 15 acquisition slots. No selected track meeting this criterion subsequently contributed a distant anchor. Each selected track failing the criterion subsequently contributed at least one. All 652 Guarded and 326 Silhouette windows containing a distant anchor warned on the control. This diagnostic uses the known simulation trajectory after selection. Proximity alone does not establish identity.

Guarded coverage increased from 11,102 to 14,874 of 15,840 scheduled windows. The fraction of usable windows warning without displacement rose from 756/11,102 (6.8%) to 1,697/14,874 (11.4%). The 533 additional forward warnings brought the total to 1,453. On the additional schedule the [analytical calculation](PROJECTION_ACQUISITION.md) warned on 394 controls, 380 in common with the measured result. It produced 652 new forward warnings, 445 in common. Its own eligible packets and exact image points can differ from the measurements.

| Guarded change per scheduled window, percentage points | Pooled | Equal passage weights | Omit one passage | Omit one aircraft seed |
|---|---:|---:|---:|---:|
| Usable | +23.81 | +29.10 | +25.35 to +32.74 | +25.30 to +37.42 |
| Unshifted warning | +5.94 | +7.26 | +2.51 to +8.17 | +2.25 to +9.34 |
| New forward warning | +3.36 | +4.11 | +2.92 to +4.63 | +1.95 to +5.29 |

Four settings contributed exactly 163 Guarded warnings each with a distant anchor. All four involved the same passage. The nine simulated passages share motion with detector development. The omission ranges describe sensitivity to the composition of this panel. Repeated settings and report histories cannot establish performance on independent flights. The method also assumes a fixed camera and can favor an unrelated object moving rapidly across the image.

## Reproduction and checks

```powershell
python -B -m unittest airwatch.test_projection_tie_motion
python -B -m airwatch.projection_tie_motion_study Results/prefix.sqlite Results/report-projection.sqlite Results/single-schedule.sqlite Results/vectors.sqlite Results/pixel-clock.sqlite Results/acquisition.sqlite Results/single/complete.local.json Results/tie-motion.sqlite Results/projection_tie_motion.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

Supply the linked private inputs and fresh outputs as in the [extended selection replay](PROJECTION_WAIT.md). The archive also records every shared slot, displacement score and proximity result. To check the concentration of distant selections, group the following counts on the local archive.

```sql
SELECT profile, prefix_near, COUNT(*), COUNT(DISTINCT passage)
FROM views WHERE rule='margin' AND initial='ambiguous'
GROUP BY profile, prefix_near;
```

A separate reconstruction used raw exposure sets, scalar medians, a nearest-frame search, direct projection and squared residuals. It verified 52,494 frame outputs and 39,302 retained points per rule, all 316,800 decisions including missing entries and 8,160 fields in 120 rows. The largest absolute residual difference was below 0.000000001 scaled units. The two rules reuse the same data. The `all` rows include their five setting rows. The [waiting study](PROJECTION_WAIT.md) defines the window and encounter fields. The prefix fields record which selections met the proximity criterion and whether any later contributing anchor was distant or none was available.
