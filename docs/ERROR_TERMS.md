# Why forward and backward discrepancies scored differently

**The optical estimate trailed the simulated B739 by 10.96 m on average during the sunset crossing.** That bias made a +25 m report shift unusually easy to detect and a −25 m shift easy to miss. Removing just the optical error in retrospective scoring raised backward detections from 76 to 254 of 284, while forward detections fell from 283 to 212. These are outcomes with simulated truth substituted for a measurement. No new detector has achieved that correction.

[All terms and paired decisions](metrics/error_terms.csv) · [Decomposition](../airwatch/error_terms.py) · [Replay](../airwatch/error_terms_study.py) · [Passage analysis](REPORT_SCREEN.md)

## The same crossing in three skies

The first two error columns are signed along the direction of motion. Positive means the report appears farther along than the camera estimate. The optical term measures true position minus optical estimate at the optical query time. The total includes the transferred clock error, packet jitter and simulated radio noise.

| Moving Guarded | Usable | Mean optical term | Mean total | False at 0 m | Correct +25 m | Correct −25 m |
|---|---:|---:|---:|---:|---:|---:|
| Cold-front rain | 284 | +1.67 m | +0.25 m | 0 | 240 | 237 |
| Midday | 282 | +4.95 m | +3.55 m | 1 | 249 | 163 |
| Sunset | 284 | +10.96 m | +9.54 m | 10 | 283 | 76 |

At sunset the **mean absolute** optical contribution along the track was 10.96 m, versus 0.50 m perpendicular to it. Removing only the clock contribution left two false warnings, one of them new, and reduced backward detections to 29. Timing and optical biases can partially cancel. A single direction or an overall average hides this interaction. This is one repeated simulation, so the result does not isolate a general effect of sunlight.

## Change one error contribution at a time

The same 3,676 moving-view windows survive every row. All come from five simulated passages under three skies, with 96 repeated schedules and three non-overlapping four-report windows. There is no additional target age in this panel.

| Removed in scoring | False at 0 m | Correct +25 m | Correct −25 m |
|---|---:|---:|---:|
| Nothing | 11 | 3,138 | 3,214 |
| Optical error | 0 | 3,192 | 3,439 |
| Transferred clock error | 2 | 3,450 | 3,236 |
| Packet jitter | 12 | 3,153 | 3,203 |
| Radio position noise | 8 | 3,297 | 3,243 |

The optical substitution recovered 312 backward detections but lost 87 elsewhere. Fixing the clock contributed the largest net gain for forward detections in this panel. The results are conditional on the original successful acquisitions and clock queries. The [unavailable A320neo windows](REPORT_SCREEN.md) stay missing throughout.

With a further 100 ms of hidden target age, the added timing error alone averaged −4.28 m along track. Forward detections fell to 2,013. Removing the optical term alone in that scenario raised the count to only 2,050. Correcting image bias cannot resolve unknown position age.

## Accounting and replay

For each usable report take consecutive differences between these horizontal positions, in order.

1. Measured optical position at the estimated time.
2. True trajectory at that query time.
3. True trajectory at receipt minus the common 500 ms offset.
4. True trajectory after subtracting any extra target age.
5. True trajectory after adding packet jitter.
6. Simulated report position with measurement noise.

The five differences correspond to image, clock, extra age, jitter and noise. Average them over the original [usable comparisons](PIXEL_CLOCK.md#independent-measurements-and-limits). Resolve each mean against the normalized mean horizontal course and its rightward perpendicular. Remove one two-dimensional mean contribution, leaving the original motion direction and report selection unchanged. Reapply the same 20 m warning and signed 25 m tests. Effects across terms do not add linearly. The total row removes the entire discrepancy as a check. Columns ending in `_on` or `_off` count decisions that changed when the term was removed.

```powershell
python -B -m airwatch.error_terms_study Results/pixel-clock.sqlite Results/grid-fit.sqlite Results/vectors.sqlite Results/error-terms.sqlite Results/error_terms.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_error_terms
```

The local v1 database links 500 panels by take, scenario and clock arm. Decode the terms as (288,5,2) float64 using the [turn decoder](../airwatch/turn_study.py). Axes are draw then window, term, and east/north in meters. Missing windows retain NaNs. The study checks the last term against the separately stored noise draw. The terms summed back to the measured discrepancy across all 77,386 supported windows, including reused conditions and both fixed pipelines. Independently summing the other four terms reproduced full-cohort false and signed correct counts for each removal.
