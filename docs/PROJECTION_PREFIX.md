# Why did appearance counts tie?

**In every Guarded tie the leading tracks appeared on exactly the same frames. On each of the 763 frames with those tracks, at least two of their boxes were disjoint.** Extending the count from two to four seconds left the same leaders tied in all 15 recordings. The camera had multiple spatially distinct candidates with identical appearance histories over the first two seconds.

[Plan](PROJECTION_PREFIX_PLAN.md) · [Aggregate data](metrics/projection_prefix.csv) · [Calculations](../airwatch/projection_prefix.py) · [Replay](../airwatch/projection_prefix_study.py) · [Tests](../airwatch/test_projection_prefix.py)

## What the camera recorded

We retained every track with the highest appearance count in the first 60 exposure slots, provided the count reached 15. The measurements below use the original single-camera traces. No trajectory, aircraft class or reported position entered the count.

| Observation in tied recordings | Guarded | Silhouette |
|---|---:|---:|
| Recordings with ties / 55 | 15 | 5 |
| Exactly two leaders | 12 | 5 |
| Exactly three leaders | 3 | 0 |
| Identical sets of appearance times | 15 | 5 |
| Available exposures in these prefixes | 880 | 298 |
| At least one leader present | 763 | 258 |
| All leaders present | 763 | 258 |
| At least one disjoint pair of boxes | 763 | 258 |
| Every pair overlaps by at least 0.5 IoU | 0 | 0 |
| Same set still tied at four seconds | 15 | 3 |

We constructed axis-aligned boxes from the measured centers, widths and heights and computed the intersection area divided by the union area (IoU). On each exposure with at least two leaders we recorded the smallest IoU and the greatest distance between their anchors. The median of these maximum distances was 384.5 pixels for Guarded and 193.0 for Silhouette. Normalizing each pair's distance by its larger box width before taking the maximum gave medians of 2.73 and 1.46 box widths. With three leaders a disjoint pair does not imply that all three boxes were disjoint.

## Comparison with the intended aircraft after selection

The available trajectory begins at 1.5 s. We projected the intended aircraft origin on the final 15 slots of the two-second prefix. A candidate qualified if its anchor fell strictly within half the measured box width or 8 pixels, whichever was larger, on at least 8 of the 15 scheduled slots. A missing exposure contributed no proximity evidence.

| Count of qualifying leaders | Guarded accepted | Guarded tied | Silhouette accepted | Silhouette tied |
|---|---:|---:|---:|---:|
| Zero | 1 | 0 | 5 | 1 |
| One | 39 | 15 | 35 | 4 |
| More than one | 0 | 0 | 0 | 0 |

All 15 Guarded ties had a single qualifying candidate. The *reference* identifies that candidate in this diagnostic. The optical selection rule did not know which candidate was close. Agreement with the intended origin over half a second cannot establish track identity or continuity over the rest of the passage. The ten Silhouette recordings with an empty or short prefix had no eligible leader and are excluded from this table.

## Which opportunities were missing?

We grouped the [planned analytical windows](PROJECTION_ACQUISITION.md) by the outcome of the original selection. These counts use exact projected image points, the planned exposure schedule and the original simulated report errors and loss. They do not credit the detector with measurements it lacked.

| Guarded prefix | Recordings | Scheduled | Usable | Unshifted warnings | New 25 m forward | New 25 m right |
|---|---:|---:|---:|---:|---:|---:|
| Accepted | 40 | 11,520 | 11,315 | 563 | 832 | 10,752 |
| Tied | 15 | 4,320 | 4,260 | 552 | 828 | 3,708 |
| All | 55 | 15,840 | 15,575 | 1,115 | 1,660 | 14,460 |

The 15 tied recordings accounted for 828 of 1,660 analytical forward warnings (49.9%) and 3,708 of 14,460 rightward warnings (25.6%). The underlying passages also differed. Six of nine passages contributed to the tied group. Its forward warnings represented 5.23% of all 15,840 scheduled windows, or 6.39% giving each passage equal weight. Omitting one passage gave 4.06–7.19%, and omitting one aircraft seed gave 3.77–8.21%. These ranges quantify dependence on the panel composition.

A timing extension alone [failed to distinguish](PROJECTION_WAIT.md) these optical tracks. Using the report under test to choose among them would favor agreement with that report. A separate optical cue can be evaluated against the reference after selection. The data here describe a development panel with one intended subject per view.

## Reproduction

```powershell
python -B -m unittest airwatch.test_projection_prefix
python -B -m airwatch.projection_prefix_study Results/wait.sqlite Results/report-projection.sqlite Results/single-schedule.sqlite Results/vectors.sqlite Results/acquisition.sqlite Results/single/complete.local.json Results/prefix.sqlite Results/projection_prefix.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The replay uses private parent archives and the [standalone optical traces](SINGLE_SCHEDULE.md). Supply fresh destinations. The local archive retains the available and missing exposures, sets of leaders, box geometry, anchor positions and distances to the simulated origin. An independent calculation using slot sets, box corners, explicit pinhole projection and the analytical residual vectors checked all 110 recordings, 6,600 scheduled prefix slots, 6,185 candidate observations and 2,160 aggregate fields in 54 rows.

In the CSV the six detailed categories partition the panel. The `accepted`, `tied` and `all` rows are overlapping summaries. `represented` counts passages in the category. `event` means unshifted warning on controls and new warning on a displaced copy. `panel_pp` uses all scheduled windows as denominator. Equal-passage and omission estimates count these same events, assigning zero contribution from recordings outside the category. Median spatial statistics require multiple leaders on an exposure. Empty medians are undefined.
