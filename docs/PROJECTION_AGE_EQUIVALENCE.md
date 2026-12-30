# A delay and a displacement can give the same image warning

**In 11,102 comparable Guarded windows, the warning changed only five times when we exchanged 100 ms of added report age for a rearward displacement equal to one tenth of the instantaneous horizontal speed in metres per second.** Both conditions introduced 42 warnings on previously quiet controls, with 40 in common. The position changes were constructed from the simulated flight path. The camera had no estimate of the added delay.

[Plan](PROJECTION_AGE_EQUIVALENCE_PLAN.md) · [Aggregate data](metrics/projection_age_equivalence.csv) · [Calculations](../airwatch/projection_age_equivalence.py) · [Replay](../airwatch/projection_age_equivalence_study.py) · [Tests](../airwatch/test_projection_age_equivalence.py)

## What changes over 100 ms?

For a report representing time $t$ we compared four simulated positions. Write $p$ for the true trajectory in metres, $v_H$ for the horizontal velocity in m/s, and $h=0.1$ s. The third coordinate is height. We added the same position error to each alternative.

| Stream | Horizontal coordinates | Height |
|---|---|---|
| Original | $p_H(t)$ | $p_U(t)$ |
| Rearward | $p_H(t)-h v_H(t)$ | $p_U(t)$ |
| Older horizontal | $p_H(t-h)$ | $p_U(t)$ |
| Older | $p_H(t-h)$ | $p_U(t-h)$ |

The older report samples the trajectory earlier. The rearward report stays at its original time and changes position horizontally. The displacement varies over the passage. For constant velocity in level flight the two constructions coincide. The intermediate stream separates the effects of approximating horizontal travel and retaining the original height. Each projection uses the same camera calibration and measured anchor. We evaluated the norm of the mean image residual scaled by 1,000 divided by focal length in pixels. The threshold remained five.

The detector supplied the [original measurements](REPORT_PROJECTION.md) without seeing the reports. Report generation used simulated velocity and the trajectory interpolated on the 10 Hz grid. The arrival schedule, age estimate, jitter, packet loss and nearest exposure were identical across alternatives. All four streams retained identical packet masks. The [earlier timing analysis](PROJECTION_AGE_PAIRS.md) required support across additional exposure choices and retained ten fewer Guarded windows. Here we kept the original exposure selection.

## Paired decisions

| Count | Guarded | Silhouette |
|---|---:|---:|
| Scheduled | 15,840 | 15,840 |
| Insufficient observations | 4,738 | 4,645 |
| Matched windows | 11,102 | 11,195 |
| Original warnings | 756 | 1,762 |
| Rearward warnings | 771 | 1,768 |
| Older warnings | 770 | 1,767 |
| Both warn | 768 | 1,766 |
| Rearward only | 3 | 2 |
| Older only | 2 | 1 |
| Neither warns | 10,329 | 9,426 |
| Disagreement among matched windows | 5/11,102 | 3/11,195 |
| Disagreement when either warns | 5/773 | 3/1,769 |
| New warnings, rearward | 42 | 31 |
| New warnings, older | 42 | 32 |
| Shared new warnings | 40 | 31 |

The two conditions disagreed on 0.045% of comparable Guarded windows and 0.65% of windows in which either warned. Restricting the comparison to a quiet original and a new warning under at least one alternative gave four differences among 44 events. The 42 new warnings in each condition concern much smaller displacements than the [25 m shift](REPORT_PROJECTION.md).

## Continuous image differences

For Guarded the horizontal displacements ranged from 2.05 to 7.70 m, with a median of 6.42 m across 37,536 contributing report and exposure pairs. Repeated histories and renderings count again. In the following table the vector difference is the older residual minus the rearward residual. Image coordinates increase rightward and downward. Each norm is taken after averaging over the same reports.

| Difference in scaled image coordinates, Guarded | Median | 95th percentile | Maximum |
|---|---:|---:|---:|
| Signed horizontal component | 0.000100 | 0.000633 | 0.000858 |
| Signed vertical component | 0.001869 | 0.027340 | 0.054287 |
| Norm of total difference | 0.003874 | 0.093668 | 0.125790 |
| Norm from changing horizontal coordinates alone | 0.000233 | 0.001059 | 0.001593 |
| Norm from then changing height | 0.003828 | 0.093662 | 0.125783 |

The two contributions sum as vectors. Their norms need not add. Changing the horizontal coordinates to the earlier trajectory point changed no decisions in either profile. Changing height then accounted for all five Guarded and three Silhouette differences. None of the matched Guarded vectors were exactly equal. Since the measured anchor cancels in a paired subtraction, the small difference between continuous residuals describes the projected positions on the selected schedule. It does not measure optical precision.

## Passage sensitivity and scope

| Guarded outcome per scheduled window, percentage points | Pooled | Equal passage weights | Omit one passage | Omit one aircraft seed |
|---|---:|---:|---:|---:|
| Older minus rearward warnings | −0.0063 | −0.0077 | −0.0174 to +0.0087 | −0.0198 to +0.0099 |
| Older minus rearward new warnings | 0 | 0 | −0.0174 to +0.0174 | −0.0198 to +0.0198 |
| Different decisions | 0.0316 | 0.0386 | 0.0174 to 0.0434 | 0.0198 to 0.0496 |

Two of the nine passages contributed the five different Guarded decisions. The same motions entered detector development. The omission ranges describe sensitivity to those passages. Similar binary outcomes at one threshold leave open how much information a different statistic could extract. This paired replay cannot establish the cause of an observed discrepancy, the distinguishability of arbitrary shifts, or a field detection limit.

## Reproduction

```powershell
python -B -m unittest airwatch.test_projection_age_equivalence
python -B -m airwatch.projection_age_equivalence_study Results/anchors.sqlite Results/pixel-clock.sqlite Results/report-projection.sqlite Results/vectors.sqlite Results/age-equivalence.sqlite Results/projection_age_equivalence.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

Supply the linked private inputs and fresh outputs. The archive records the represented epochs, reasons for missing pairs, contributing frames, offset lengths, masks, residuals, decisions, common support and vector differences. It links to the original optical and simulated report data by file digest.

A separate calculation regenerated the random schedules and correlated errors, searched the exposure slots directly and projected the four positions using the camera axes. Squared scores, set operations and sorted sample quantiles recovered all 126,720 decisions including missing entries and 200 aggregate fields. The maximum absolute residual difference was below 0.000000001 scaled units.
