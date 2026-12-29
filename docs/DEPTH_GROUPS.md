# Weighting flight paths changes which depth method looks best

**The apparent gain in backward detections reversed when each moving passage received equal weight.** The robust sky model gained 1.01 percentage points when pooling the 3,676 matched four-report windows. It lost 0.45 points when averaging the five flight paths equally. A difficult A320neo approach contributed only 284 windows and the B739 crossing contributed 850. Their changes were −9.86 and +9.76 points respectively.

[All 704 comparisons](metrics/depth_groups.csv) · [Grouping and sensitivity calculations](../airwatch/depth_groups.py) · [Paired study](../airwatch/depth_group_study.py) · [Depth models](ANCHOR_DEPTH.md)

## Optical position

Changes below are model minus the previous 4 m cap, in meters. Negative values mean lower mean 3D error. Pair optical estimates at the same tick and require both methods to have a state. The last column is the smallest and largest equal-passage change when omitting each underlying path in turn.

| Second view | Method | Pooled change | Equal-passage change | Paths with lower error | Omit one path |
|---|---|---:|---:|---:|---:|
| Moving | Pooled ridge | −0.128 | +0.053 | 3/5 | −0.261 to +0.169 |
| Moving | Robust by sky | −0.471 | −0.239 | 4/5 | −0.649 to +0.037 |
| Moving | Mean by sky | −0.325 | −0.309 | 5/5 | −0.363 to −0.169 |
| Fixed | Robust by sky | −0.353 | −0.417 | 7/9 | −0.565 to −0.285 |
| Fixed | Mean by sky | −0.029 | +0.025 | 5/9 | −0.039 to +0.083 |

The robust sky model's mean position change stayed favorable on the fixed cohort after removing all passages of any one aircraft seed, ranging from −0.507 to −0.226 m. Its equal-path rate of errors of at least 20 m nevertheless increased by 0.166 percentage points. Neither sky model dominates across both camera conditions.

## Radio comparison

These moving-camera changes use [independent donor timing](PIXEL_CLOCK.md) and report percentage points. Require at least two of the **same usable packets** in each four-report window. The decision at zero displacement is a false warning. A correct warning at ±25 m must point to the correct side.

| Extra age | Method | Correct +25 m | Correct −25 m | False at 0 m |
|---|---|---:|---:|---:|
| None | Mean by sky | +0.57 | +0.77 | −0.14 |
| None | Robust by sky | +0.39 | −0.45 | −0.16 |
| 100 ms | Mean by sky | −0.52 | +1.22 | +0.02 |
| 100 ms | Robust by sky | +3.40 | +0.99 | +0.19 |

With no additional age, omitting any one moving passage left the simpler mean model ahead by 0.24–0.88 points forward and 0.23–1.12 backward. With 100 ms additional age its forward result instead declined under every single omission. The robust model's forward improvement under the extra delay came with more false warnings. Both models use a known sky preset.

## Statistical data and reproduction

```powershell
python -B -m airwatch.depth_group_study Results/anchor-depth.sqlite Results/grid-fit.sqlite Results/pixel-clock.sqlite Results/vectors.sqlite Results/depth-groups.sqlite Results/depth_groups.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_depth_groups
```

The private v1 database links the 70 Guarded takes to the [original optical estimates](ANCHOR_DEPTH.md) and simulated report schedules. Use the `analysis` view for a long table of 24,640 groups by take, method, scenario, clock arm and metric. Preserve these conventions when deriving new estimates.

* `n` is the paired or scheduled denominator. `current` and `reference` are sums in the indicated units, with binary outcomes multiplied by 100. Sum each numerator and its denominator within a passage before dividing. Retain zero-denominator groups as missing observations. There are 2,711 such rows.
* For each method, use `_matched_pct` for the same reports and `_scheduled_pct` for the whole schedule using each method's own support. Always include availability alongside scheduled warning counts. Missing data cannot show a clean comparison.
* Use the `windows` table for paired event analyses. Decode codes and intersection masks as (96,12) uint8 arrays. Decode own, paired and reference flags as (96,3) uint8 in draw then window order. Bit positions from zero encode availability, false warning, forward hit, backward hit, forward reversal and backward reversal. The reference uses the paired intersection. For reference outcomes on its original support use the cap4 row.
* In the public CSV, current and reference are equal-passage means. Changes of percentage metrics are percentage points. The deletion ranges describe dependence on which paths were included. They are not confidence intervals. Models remain fixed during deletion. Their training sets overlap across held-out folds.

The fixed and moving experiments share five paths. The larger fixed set has nine paths from the same five aircraft seeds. Weather and camera variants, timing draws, forward and backward offsets, and adjacent windows must stay grouped for later inference. A separate check verified all 887,040 scheduled window masks and outcomes and recomputed every deletion range.
