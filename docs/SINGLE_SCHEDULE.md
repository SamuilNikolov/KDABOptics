# Does the paired recording setup affect the single-camera result?

**Camera A alone reproduced all 52,494 frame outputs across both detector profiles on the original schedule.** Restoring 64 camera A exposures omitted by the pairing rule changed the number of usable Guarded windows from 11,102 to 11,111 out of 15,840. The main directional finding held. On the full schedule, a 25 m forward displacement triggered 1,627 warnings and a 25 m rightward displacement triggered 11,111. The unshifted stream triggered 758.

## Reproduction on identical inputs

Each profile used the same 26,247 exposures from 55 recordings. Together these produced 52,494 frame comparisons, including frames with no detections. Those frames contained 39,086 Guarded rows and 27,504 Silhouette rows. Every compared track identifier, type call, center, anchor, width and height matched exactly, including row order. The selected tracks, post-selection observations, matched report times, visibility flags, packet masks and residuals also matched the primary archive in the checked scenarios.

Of 26,400 scheduled exposures per camera, A had 26,311 and B had 26,336. At 1,413 shared exposures B could not supply a registered image. The primary comparison still retained 1,061 Guarded and 1,006 Silhouette post-selection points at such times from A. The original software used raw frame membership for pairing. A later registration failure in B did not censor A.

## Full versus common camera A timeline

Five recordings had additional exposures. Each profile selected a track in the same 40 of 55 recordings on both schedules. No numeric lock changed. The opening counts changed for two recordings per profile. A temporal recognizer can change observations on later frames even when the target selection stays fixed. At shared retained exposures, 320 Guarded and 376 Silhouette anchors changed.

| Quantity | Guarded common | Guarded full | Silhouette common | Silhouette full |
|---|---:|---:|---:|---:|
| Retained post-selection points | 16,203 | 16,248 | 16,182 | 16,236 |
| Usable windows | 11,102 | 11,111 | 11,195 | 11,202 |
| Unshifted warnings | 756 | 758 | 1,762 | 1,760 |
| 25 m forward | 1,625 | 1,627 | 2,513 | 2,512 |
| 25 m behind | 1,512 | 1,514 | 2,381 | 2,380 |
| 25 m right | 11,102 | 11,111 | 11,192 | 11,199 |
| 25 m left | 11,074 | 11,088 | 11,163 | 11,170 |

Guarded gained nine usable windows and lost none. Silhouette gained nine and lost two. Among windows usable on both schedules, no warning changed for the controls or the forward, backward and rightward displacements. The 25 m leftward Guarded case had seven changes on shared support. Six additional warnings involved different report masks. One warning cleared while using the same reports. Nine further warnings came from newly supported windows. This accounts for the net increase of 14.

This panel had very little missing camera A input due to pairing, just 64 of 26,311 available exposures. The experiment cannot predict the impact of a sustained camera outage. The original [primary analysis](REPORT_PROJECTION.md) remains unchanged.

## What changed when camera B was removed

The [predefined check](OPTICAL_PROVENANCE_PLAN.md) held the camera A image files, calibration and detection profiles fixed. The original acquisition recorded the two stations separately. The paired replay took the intersection of their exposure indexes before running the recognizers. Consequently, missing B frames could remove camera A inputs. The later success of registration in camera B had no role in selecting camera A frames.

The standalone run reset recognition for every recording and profile. It first processed camera A at the paired times and checked the optical outputs against the original traces. Where additional exposures existed, a second run started from empty state with the full camera A timeline. When the timelines were identical we reused the first trace. We recomputed the two-second selection in each arm and kept all unselected or missing outcomes. Changes in numeric optical identifiers are bookkeeping differences and do not establish that the aircraft changed.

The [comparison](../airwatch/single_schedule.py) used the same 96 report histories per recording, shared delay estimate, projected report coordinates and five-unit threshold. The only intervention was the choice of camera exposures. Each schedule had three four-report windows per history. We paired by recording, profile, draw, displacement and window. A warning transition on shared support requires at least two valid reports in both schedules. We separately counted transitions with identical report membership, changed membership and gained or lost support. The same report mask can still use different exposure times or anchors.

## Reproduction with local inputs

First run the [camera A replay](OPTICAL_PROVENANCE.md). The following command expects the primary projection database, the original packet database, the two archived paired manifests, the standalone completion record and the original image roots. Supply new output names and a future UTC deadline.

```powershell
python -B -m unittest airwatch.test_single_replay airwatch.test_single_schedule airwatch.test_report_projection
python -B -m airwatch.single_schedule PROJECTION.sqlite CLOCK.sqlite ORIGINAL_PAIRS/manifest.json EXTRA_PAIRS/manifest.json OUTPUT/complete.local.json ORIGINAL_IMAGES EXTRA_IMAGES COMPARISONS.sqlite REPLAY.csv SCHEDULE.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The private comparison archive retains acquisition links, B registration failures, both exposure schedules, prefix counts, selected tracks and post-selection observations. For each draw it retains a matched exposure index or missing reason per report. The three windows store two-component residuals and four-bit report masks. The [replay summary](metrics/single_replay.csv) and [schedule results](metrics/single_schedule.csv) contain only aggregates. In the schedule table, `all` includes the whole grid and `additional` is its subset with extra A exposures. These rows overlap and must never be added together.

An independent calculation used direct pinhole coordinates and a local search over exposure times. It checked all 253,440 report matches, every four-bit mask and every decision across 316,800 scheduled windows. The maximum difference in a finite residual component was below 0.000000001 scaled units.

The check cannot distinguish the effects of scene design, model training and camera placement. Processing the same images again adds no independent flights. Neither experiment measures runtime throughput or real-world receiver delay.
