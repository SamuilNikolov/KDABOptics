# When a timing error looks like a position change

At high speed across the camera view, **more indications can accompany worse position estimates**. For the fastest group and a 25 m change, making the reported state 200 ms older increased timely correct directions from 39.5% to 52.6%. Yet the number also within 5 m of the true transverse shift fell from 2,026 to 67 out of 8,460. All 2,026 earlier successes lost credit. The 67 successes came from different opportunities.

This is a secondary analysis of the [Confirm904 analytical histories](CONFIRM_RESULTS.md). It uses the previously selected rule without the later motion correction. The two arms share geometry, measurement noise and imposed spatial shift. Only the age of the reported position changes at onset. This tests a relative timing error in state information, distinct from buffering packets with correct timestamps.

## A 25 m lateral or vertical change

The table pools nine noise settings and both axes. Each station contributes 18 paired comparisons. Prompt means the first indication has a positive dot product with the true transverse change by two seconds, with clean prehistory and a quiet matched zero-spatial-shift control. Accurate additionally requires a transverse vector error of at most 5 m. Both use **all** opportunities as denominator. Arrows go from no added age to 200 ms extra age.

| Speed across the view (m/s) | Stations | Pairs | Prompt | Accurate | Newly accurate | Lost accuracy |
|---|---:|---:|---:|---:|---:|---:|
| Under 12.5 | 1,217 | 21,906 | 81.0% → 80.6% | 54.7% → 52.7% | 695 | 1,142 |
| 12.5 to under 25 | 605 | 10,890 | 75.1% → 74.7% | 50.5% → 37.7% | 712 | 2,111 |
| 25 to under 50 | 928 | 16,704 | 65.4% → 64.3% | 43.8% → 10.4% | 756 | 6,337 |
| At least 50 | 470 | 8,460 | 39.5% → 52.6% | 23.9% → 0.8% | 67 | 2,026 |

The same risk appears with larger spatial changes. Under nominal errors at 50 m/s or faster, a 100 m lateral or vertical shift gave the right direction promptly on **940/940** opportunities at both ages. The accurate count dropped from 837 to **1**. This distinguishes evidence of disagreement from a dependable distance estimate.

## Interpretation

For short time offsets, the apparent displacement is approximately transverse speed times the timing offset. The three bin edges correspond to 2.5, 5 and 10 m at 200 ms. Use an independent timing check before quoting a displacement. See [lag sensitivity](LAG_RESULTS.md) for the cost of applying a correction when the clocks were already aligned.

The bins use simulator geometry at onset for scoring only. The analysis projects horizontal speed, aspect and climb onto the initial ray and removes this radial component from velocity. A separate check against centered position differences at ±0.1 s on all 1,600 circuit stations found a maximum speed difference below 0.0012 m/s and zero bin changes. The remaining 1,620 turning passes have an analytical initial velocity. Different bins contain different trajectories, ranges and viewing angles. These descriptive comparisons reuse stations and do not establish a field threshold or an isolated effect of speed. No images were processed.

## Reproduce

Run `python -m airwatch.geometry_timing` from the repository root with standard Python to verify 289,800 matched comparisons, rebuild the [summary](metrics/geometry_921/summary.csv) and reconcile both arms against the original tables. The [manifest](metrics/geometry_921/manifest.json) binds the archive to the original measurement digest. With the complete local receipts, add `--source Results/Recognition/weather/Confirm904 --publish Results/GeometryAudit` to reconstruct the pairs at a new path.

In [paired.csv](metrics/geometry_921/paired.csv), the zero-based index corresponds to [stations.csv](metrics/confirm_904/stations.csv) in file order. Read the ten-digit fields as strings, preserving leading zeroes. The first five digits give lateral shifts of 10, 15, 25, 50 and 100 m and the next five give vertical shifts in the same order. Grade 0 means no indication, 1 fails the control, prehistory or direction check, 2 passes those checks but is late, 3 is prompt with error over 5 m and 4 is prompt and accurate. Gains and losses in each summary column are paired at that specific grade threshold.
