# How large would the lateral discrepancy look when a warning appears?

**Without any injected displacement, 188 of 756 warning windows showed an apparent lateral discrepancy of at least 25 m. All 188 came from one recording.** These same windows yielded every wrong sign when the reported positions were moved 25 m to the left. The camera test and the distance estimate share the same optical measurements. A large value on the display cannot independently confirm a warning.

[Plan](PROJECTION_DISPLAY_PLAN.md) · [Results](metrics/projection_display.csv) · [Calculation](../airwatch/projection_display.py) · [Tests](../airwatch/test_projection_display.py)

## Selection changes the errors a user would see

The original [image test](REPORT_PROJECTION.md) compared a projected report with an independently selected optical track. For each usable four-report window we took the [signed distance to the bearing plane](PROJECTION_BEARING.md) and compared it with the injected horizontal component to the aircraft's right. That component is zero in controls and for displacements along the course. All calculations here use the original fixed threshold. No control subtraction enters the signed estimate.

The primary Guarded replay with shared age correction had 15,840 scheduled windows. The same 11,102 were usable in all five conditions, each with a finite signed estimate. Displacements below are 25 m. Distances and errors are in meters.

| Reports and selection | Windows | Median estimate | Median absolute error | 90th percentile absolute error | Absolute estimate at least 25 m |
|---|---:|---:|---:|---:|---:|
| Unchanged, all usable | 11,102 | −0.22 | 1.67 | 4.22 | 188 |
| Unchanged, quiet | 10,346 | −0.28 | 1.62 | 3.95 | 0 |
| Unchanged, warned | 756 | +1.47 | 2.91 | 74.21 | 188 |
| Forward, all usable | 11,102 | −1.60 | 3.64 | 6.96 | 181 |
| Forward, warned | 1,625 | +6.26 | 6.46 | 30.95 | 181 |
| Forward, new warning | 920 | +6.43 | 6.61 | 8.81 | 0 |
| Rearward, warned | 1,512 | −5.51 | 6.45 | 39.24 | 188 |
| Left, warned | 11,074 | −25.00 | 1.69 | 4.19 | 5,624 |
| Right, warned | 11,102 | +24.55 | 1.68 | 4.20 | 4,741 |

A warning is observable from one stream. A *new* warning also requires that a matched control was quiet. The simulator provides that second stream. All 181 large apparent lateral distances in the warned forward condition occurred outside the 920 new warnings. Selecting only the new responses would hide those errors.

## Dependence on a single recording

Among unshifted warnings the mean absolute error was 15.97 m. One recording contributed 88.26% of the sum of absolute errors. Giving the nine contributing passages equal weight reduced the mean to 8.32 m, with a range of 2.42 to 9.31 m after single omissions. The failure repeats across simulated reporting histories of one recording. The 188 windows do not represent 188 independent tracking failures.

When reports were moved left, 160 of the 188 incorrect signs occurred with a warning and 28 without one. The earlier [proximity audit](PROJECTION_BEARING.md#comparison-with-the-injected-cross-track-component) found distant anchors in all 188. This comparison alone cannot establish that the tracker followed the wrong object. All windows remain in the results.

## Reproduction and limits

~~~powershell
python -B -m unittest airwatch.test_projection_display
python -B -m airwatch.projection_display Results/report-projection.sqlite Results/projection-bearing.sqlite Results/projection-display.sqlite Results/projection_display.csv --until YYYY-MM-DDTHH:MM:SS+00:00
~~~

The second command requires the matching private archives, new output paths and a future UTC deadline. Each recording retains its window decisions, mask, signed estimates and paired flags privately. The public CSV separates unavailable windows, selected windows, missing estimates and contributing passages. Empty error summaries are blank. The 90th percentile uses linear interpolation. The last column gives the largest fraction of summed absolute error attributable to one recording, expressed as a percentage.

An independent calculation recomputed the warning from the two image residual components and the estimate from the included per-report distances and radial sign. It checked 633,600 scheduled windows, all 2,736 summary values and the intersection of large control estimates with leftward sign errors by recording, reporting history and window. The 25 m magnitude is the injected test displacement. It has no established operational significance.
