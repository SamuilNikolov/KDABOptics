# What changed between noon and sunset?

**Of 264 new warnings at noon for a 25 m forward displacement, 252 had no usable sunset comparison.** The same displacement yielded 17 new warnings at sunset. Restricting the comparison to the same contributing reports and exposure times with quiet controls under both settings left 1,283 windows. Nine warned at noon and 17 at sunset. The restriction retained only three of the nine simulated passages.

[Plan](PROJECTION_SKY_PLAN.md) · [Aggregate data](metrics/projection_sky.csv) · [Calculation](../airwatch/projection_sky.py) · [Replay](../airwatch/projection_sky_study.py) · [Tests](../airwatch/test_projection_sky.py)

## Counts on the planned schedule

We paired recordings of each camera configuration by report history and four-receipt block. The [original test](REPORT_PROJECTION.md) used the shared estimate of report age and a fixed threshold of five. Each setting contributes 11 configurations, 96 histories per configuration and three scheduled windows per history. Selection uses the first 2 s of imagery. A usable window needs at least two report and image pairs. A new warning requires a quiet unshifted control using the same reports.

| Guarded setting | Tracks selected / 11 | Usable / 3,168 | Control warnings | New 25 m forward | New 25 m right | Complete replays / 1,056 | New forward on complete replays |
|---|---:|---:|---:|---:|---:|---:|---:|
| Noon | 9 | 2,540 | 149 | 264 | 2,391 | 812 | 149 |
| Backlight | 6 | 1,489 | 211 | 10 | 1,278 | 360 | 4 |
| Cold front | 11 | 3,115 | 224 | 353 | 2,891 | 1,003 | 179 |
| Sunset | 5 | 1,411 | 17 | 17 | 1,394 | 451 | 14 |
| Layered clouds | 9 | 2,547 | 155 | 276 | 2,392 | 819 | 152 |

An encounter replay counts once when all three comparisons were usable. A new encounter warning additionally requires a quiet control throughout. A recording without a selected track loses all 288 scheduled windows. Every failed Guarded selection was a tie. The apparent fall from 149 control warnings at noon to 17 at sunset included 135 noon warnings with no sunset comparison. On 1,302 windows using identical reports and exposure times, unshifted warnings rose from 14 to 17.

## Matched forward comparisons

For each setting, we partitioned gains and losses of new forward warnings relative to noon. A pair first requires usable evidence in both recordings, then identical report membership, quiet controls and equal exposure indices on the contributing receipts. The table gives gains / losses at the first unmet requirement and the remaining changes within the fully matched subset.

| Setting vs noon | Usable on one side | Different reports | Control eligibility | Different image times | Fully matched | Matched windows | Noon → setting on these windows |
|---|---:|---:|---:|---:|---:|---:|---:|
| Backlight | 0 / 257 | 1 / 0 | 0 / 3 | 3 / 0 | 6 / 4 | 933 | 4 → 6 |
| Cold front | 101 / 0 | 0 / 0 | 4 / 8 | 0 / 0 | 8 / 16 | 2,278 | 256 → 248 |
| Sunset | 0 / 252 | 0 / 0 | 0 / 3 | 0 / 0 | 10 / 2 | 1,283 | 9 → 17 |
| Layered clouds | 0 / 0 | 0 / 0 | 3 / 10 | 0 / 0 | 22 / 3 | 2,231 | 254 → 273 |

The sunset comparison lost 257 and gained 10, a decrease of 7.80 percentage points per scheduled window. Giving the nine passages equal weight gave a decrease of 9.65 points. Omitting one passage gave decreases of 6.68–10.94 points. Omitting one aircraft seed gave decreases of 4.27–12.55 points. The cold-front increase of 89 warnings was smaller than the largest absolute change for one camera configuration (100). Omitting a passage gave changes of −0.48 to +4.21 points under equal passage weights. These are sensitivity ranges on repeated views and histories.

Of the 3,168 scheduled windows per setting, 1,294 had usable Guarded observations in all five. Exactly 1,110 used the same reports, 914 also used identical exposure indices and 894 additionally had quiet controls throughout the five comparisons. On the last subset, new forward counts were 4, 6, 4, 11 and 10 in table order. Rightward displacements warned in all 894 in each setting. Such a restriction selects a narrow range of trajectories.

## Comparison with Silhouette

Silhouette provided 2,824 usable windows at noon and 2,825 in backlight. Of 2,389 windows with identical reports and exposure indices, 127 warned without displacement at noon and 700 in backlight. In the cold-front recordings, nine initial intervals had no detections, one had too few and one supplied a track. All 184 usable unshifted windows in that setting warned. No complete replay was available. No window provided an identical set of reports with quiet controls under all five settings. A conditional displacement response on that intersection is undefined.

Exposure values varied with the rendered setting. Only five of eleven camera configurations had identical frame availability across all settings. Matching frame indices does not equalize previous image history or guarantee that the tracker followed the intended aircraft. All nine passages [share motion with detector development](TRAINING_PHASE.md). These observations cannot isolate a meteorological effect or predict a field rate. A rooftop recording should preserve the exposure metadata and the intervals without an optical track, including passages lost at acquisition.

## Verification

```powershell
python -B -m unittest airwatch.test_projection_sky
python -B -m airwatch.projection_sky_study Results/report-projection.sqlite Results/projection-encounter.sqlite Results/pixel-clock.sqlite Results/vectors.sqlite Results/sky.sqlite Results/projection_sky.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The replay requires the four private inputs and fresh outputs. It checks optics apart from exposure value, passage, aircraft, simulation grid, packet retention, profile, source and all five control and displacement masks. The private archive retains exposure selection, failure codes, masks and decisions linked to the parent observations. An independent set-based reconstruction from the anchor archive checked 158,400 window decisions, including missing outcomes, and 4,400 fields in 50 aggregate rows. Public tests reconcile each shifted condition with the [geometry tables](PROJECTION_GEOMETRY.md) and the totals with the [encounter analysis](PROJECTION_ENCOUNTER.md).

In the CSV, `event` means a control warning on unshifted rows and a new warning on displaced rows. `previous` is the noon count. `unique`, `packets`, `eligibility`, `times` and `aligned` follow the partition above. `both_timed` is the fully matched denominator. `all_reports` and `all_times` require common packets and then common exposure indices across all settings. `all_timed_response` uses `all_times` for controls and `all_quiet_times` for displaced rows. The `coverage_` changes refer to usable windows. All changes in percentage points use scheduled windows. Configuration omissions use pooled counts, while passage and seed omissions give equal weight to remaining passages.
