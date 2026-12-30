# Report uncertainty and the distance shown with a camera warning

**With exact bearings at the position measurement times, 511 of 11,102 unshifted estimates fell outside the nominal 95% limits for horizontal report error (4.60%). Among the 756 windows that triggered the original image warning, 82 fell outside (10.85%).** Restricting the analysis to these warnings selects a different distribution, even when the distance is recomputed with exact bearings. Both calculations reuse the same noisy position reports.

[Plan](PROJECTION_DISPLAY_UNCERTAINTY_PLAN.md) · [162 aggregate rows](metrics/projection_display_uncertainty.csv) · [Variance calculation](../airwatch/projection_display_uncertainty.py) · [Replay](../airwatch/projection_display_uncertainty_study.py) · [Tests](../airwatch/test_projection_display_uncertainty.py)

## What is included in the limits?

For the [signed distance](PROJECTION_BEARING.md) to the observed bearing plane, let $\mathbf n_i$ be a horizontal unit normal to that plane at scheduled receipt $i$. For a fixed set $I$ of contributing reports, the variance of the mean distance due to the simulated horizontal errors is

$$
s^2=\frac{(3\ \mathrm{m})^2}{|I|^2}\sum_{i,j\in I}\rho^{|i-j|}\mathbf n_i^\mathsf T\mathbf n_j,\qquad \rho=0.9^5 .
$$

Gaps in receipt indices retain their original lengths. Reversing the sign of the whole window leaves the magnitude unchanged. We compared each absolute distance with $1.960s$ using the unrounded standard normal quantile. The interval is centered at zero. It omits errors in image measurement, timing and association. Even with the correct covariance, selection by projected image membership or an image warning can alter the fraction outside.

## Compare the same unshifted windows

We retained the original Guarded tracks, shared timing estimate and 15,840 scheduled windows. Of these, 4,738 were unavailable. For each usable window we kept the original report mask and image warning, replacing only the bearing used for the distance and its variance. “At exposure” uses the projected simulator origin at the selected exposure. “At measurement” uses the direction to the simulated aircraft when each position was measured.

| Bearing for distance | All usable, n = 11,102 | Original warnings, n = 756 | Originally quiet, n = 10,346 |
|---|---:|---:|---:|
| Measured optical point | 826 (7.44%) | 274 (36.24%) | 552 (5.34%) |
| At exposure | 559 (5.04%) | 96 (12.70%) | 463 (4.48%) |
| At measurement | 511 (4.60%) | 82 (10.85%) | 429 (4.15%) |

Substituting the exposure bearing moved 347 estimates inside the limits and 80 outside. On the original warnings alone, 184 moved inside and six outside. This is a different criterion from the [25 m magnitude comparison](PROJECTION_DISPLAY_REFERENCE.md). A large decrease can leave an estimate outside the narrower interval.

The median half-width with the measured bearing was 4.49 m. Treating reports as independent reduced it to 2.94 m. With the estimates unchanged, the count outside rose from 826 to 2,214 (19.94%). Even at the exact measurement time it rose from 511 to 1,983 (17.86%). A 95% label on an interval calculated under independence would substantially overstate its coverage in this simulation.

## Repeated observations of one track

Giving each passage equal weight increased the measured exceedance fraction from 7.44% to 10.15%. On omitting one passage at a time the equal-weight result ranged from 5.99% to 10.97%. With the exact measurement bearings the corresponding equal-weight result was 4.92%, ranging from 4.64% to 5.14%.

A separate post hoc check withheld the one recording responsible for [188 large unshifted estimates](PROJECTION_DISPLAY_REFERENCE.md#how-often-did-the-same-images-recur). This left 10,912 usable windows and 567 original warnings. Using the measured image point, 636 estimates were outside overall (5.83%) and 85 among the warnings (14.99%). With exact bearings at measurement time the corresponding counts were 502 (4.60%) and 73 (12.87%). The analysis retains that recording in all primary results. These comparisons do not give a screening rule for a new flight.

## Reproduction

~~~powershell
python -B -m unittest airwatch.test_projection_display_uncertainty
python -B -m airwatch.projection_display_uncertainty_study Results/display-reference.sqlite Results/projection-anchors.sqlite Results/report-projection.sqlite Results/pixel-clock.sqlite Results/display-uncertainty.sqlite Results/projection_display_uncertainty.csv --until YYYY-MM-DDTHH:MM:SS+00:00
~~~

The second command requires matching private inputs, fresh output paths and a future UTC cutoff. The local archive retains matched signed distances and standard deviations by recording, timing condition and scheduled window. The public file contains both trackers and four age conditions. Rows labeled “without_recording” apply only to the single sensitivity analysis above. “Left outside” counts estimates that were outside with measured bearings and moved inside with the stated bearing. “Entered outside” counts the reverse. The correlation comparison holds the bearing fixed. Percentages use the selected subset of usable windows.

An independent check intersected pixel planes for the measured directions and interpolated simulated positions at exposure and measurement times. It propagated independent innovations backwards through the four scheduled slots to verify the variance without forming a covariance matrix. The reconstruction checked 126,720 scheduled windows, 89,165 usable outcomes across the eight tracker and timing combinations, and all 2,430 numerical summaries. The checks cannot establish field coverage or attribute an individual warning to a particular cause.
