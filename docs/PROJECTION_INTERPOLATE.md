# Interpolating measured aircraft positions in the image

**Interpolation with nearest-frame fallback preserved all 11,102 usable control windows. It changed 11 control decisions, adding four warnings and removing seven.** Requiring observations on both sides whenever an exact exposure was unavailable lost 63 windows and changed the contributing reports in another 258. These changes refer to the original simulated reports and the fixed threshold of five.

[Analysis plan](PROJECTION_INTERPOLATE_PLAN.md) · [40 aggregate rows](metrics/projection_interpolate.csv) · [Time selection](../airwatch/projection_interpolate.py) · [Archive replay](../airwatch/projection_interpolate_study.py) · [Tests](../airwatch/test_projection_interpolate.py)

## What is interpolated?

We retained the Guarded optical track selected in the opening two seconds. At the requested time, the strict rule used an exact observation when available. Otherwise it required the closest observation on each side, both within 50 ms, after or at lock and no later than receipt. For an image point $a$ and request $t$ between times $u$ and $v$, we used $a(u)+(a(v)-a(u))(t-u)/(v-u)$. The fallback rule used the original nearest exposure when only one side was available. Neither rule used the reported coordinates to choose the observations.

Each simulation stream scheduled 63,360 slots. The 10,025 dropped reports were counted first. Among the remainder, 14,643 lacked an accepted track and 869 had no match. The [nearest-frame rules](PROJECTION_FRAME_TIE.md) could therefore use 37,823 observations. Of these, 12,382 were exact, 13,613 were midpoints, 11,468 had an asymmetric bracket and 360 had only one side. These counts describe the simulated time grid.

## Results on the original reports

The table counts control warnings and **new** warnings following a 25 m shift. A new warning requires a quiet control with matching report membership under that rule. Each row has 15,840 scheduled windows.

| Image rule | Usable | Control | Forward | Behind | Right | Left |
|---|---:|---:|---:|---:|---:|---:|
| Nearest, earlier on a tie | 11,102 | 756 | 920 | 809 | 10,346 | 10,346 |
| Nearest, later on a tie | 11,102 | 752 | 893 | 822 | 10,350 | 10,350 |
| Strict interpolation | 11,039 | 750 | 907 | 819 | 10,289 | 10,289 |
| Interpolation with fallback | 11,102 | 753 | 908 | 820 | 10,349 | 10,349 |

Strict interpolation retained identical reports in 10,781 usable controls. Of these, 725 warned originally and 722 after interpolation. The remaining 28 of the 750 warnings occurred in windows with different contributing reports.

The fallback rule retained the original report membership. On the 10,342 controls quiet under both fallback and original rules, forward warnings changed from 918 to 901, with one gain and 18 losses. Rearward warnings changed from 805 to 817, with 13 gains and one loss. Every such control warned under both lateral shifts.

## A common set across all rules

To compare the directions without changing the controls, we required identical report membership and a quiet control under **all four rules**. This retained 10,049 windows. Both interpolation methods necessarily agree on this set.

| Tie or interpolation rule | Forward | Behind | Forward minus behind |
|---|---:|---:|---:|
| Earlier | 913 | 801 | 112 |
| Later | 879 | 819 | 60 |
| Interpolated | 897 | 813 | 84 |

Relative to the original rule the directional difference fell by 28 windows, or 0.18 percentage points of all scheduled windows. Giving each passage equal weight gave a reduction of 0.20 points (0.14–0.22 after omitting one passage). The difference decreased on eight of nine passages and was unchanged on one.

In the separate stream with 100 ms of added report age, 10,036 windows met the same conditions. The corresponding differences were −280, −345 and −313. The rearward response exceeded the forward response under every rule. Interpolating the measured image point leaves the estimated time of the report unchanged. The [localization comparison](PROJECTION_INTERPOLATE_ERROR.md) measures error at the requested and actual measurement times separately.

## Reproduction and verification

~~~powershell
python -B -m unittest airwatch.test_projection_interpolate
python -B -m airwatch.projection_interpolate_study Results/projection-frame-tie.sqlite Results/pixel-clock.sqlite Results/report-projection.sqlite Results/projection-interpolate.sqlite Results/projection_interpolate.csv --until YYYY-MM-DDTHH:MM:SS+00:00
~~~

The second command requires matching private inputs, fresh output paths and a future UTC cutoff. The archive retains frame indices, weights, reasons, timing, masks, residual vectors, decisions and provenance for each replay. Comparisons assume that the exposures recorded before receipt are available. They omit camera delivery and processing delay.

The slot breakdown repeats across rules and displacements. The `matched` columns compare each rule with earlier selection on identical reports. A control event is a warning. A displaced event requires a new warning. The `paired` columns further require both controls to be quiet. The `common` columns apply that requirement across all four rules and both lateral and longitudinal directions. The control rows carry the forward-minus-behind contrast and its change from earlier selection per scheduled window.

Exhaustive tests compared all subsets of five exposures at 45 query times and four receipt times. An independent calculation reproduced 506,880 endpoint and weight assignments, 633,600 window decisions and their masks, and 1,024 numerical summary entries. All residual components agreed within $10^{-10}$ scaled units. The earlier-exposure rule remains the primary result.
