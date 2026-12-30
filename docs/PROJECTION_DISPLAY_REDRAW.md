# Does the signed distance independently corroborate an image warning?

**Even with exact bearings at the position measurement times, 82 of 756 unshifted warnings had a lateral distance outside the nominal 95% limits. With fresh horizontal report errors the expected count on those same windows was 37.8.** Both the image warning and the original signed distance use the same reported positions. The distance therefore carries information already used to select the warning.

[Plan](PROJECTION_DISPLAY_REDRAW_PLAN.md) · [81 aggregate rows](metrics/projection_display_redraw.csv) · [Calculation](../airwatch/projection_display_redraw.py) · [Replay](../airwatch/projection_display_redraw_study.py) · [Tests](../airwatch/test_projection_display_redraw.py)

## What changes in the calculation?

We retained the original [control windows](PROJECTION_DISPLAY_UNCERTAINTY.md), including report membership, observation times, image points and warning decisions. Only the horizontal report errors used to compute distance were replaced. The replacement sequence was independent of the original errors, with the same standard deviation of 3 m per axis and correlation of $0.9^5$ between consecutive scheduled receipts. We calculated the expectation directly.

For each choice of bearings we projected the true horizontal positions relative to the camera onto the bearing normals and averaged over the included reports. Call this mean $b$ and the standard deviation of the projected mean error $s$. For an independent draw, the mean distance before sign reversal has distribution $N(b,s^2)$. The sign reversal does not affect its magnitude. With $z=\Phi^{-1}(0.975)$, the probability of falling outside the fixed limits is

$$
P(|D|>zs)=\Phi(-z-b/s)+\Phi(-z+b/s).
$$

At the true measurement epochs the exact rays pass through the aircraft, so $b=0$ and this probability is 5% for every usable window. This value follows from the model. The observed proportions use the original reports.

## What changes after selection?

The primary comparison uses Guarded with the shared age correction. Values are percentages outside the limits, observed first and expected with fresh errors second.

| Bearing for the distance | All usable, n = 11,102 | Original warnings, n = 756 | Originally quiet, n = 10,346 |
|---|---:|---:|---:|
| Measured optical point | 7.44 / 7.67 | 36.24 / 29.18 | 5.34 / 6.10 |
| At exposure | 5.04 / 5.48 | 12.70 / 5.47 | 4.48 / 5.48 |
| At measurement | 4.60 / 5.00 | 10.85 / 5.00 | 4.15 / 5.00 |

With the measured point, 274 of 756 distances were outside the limits. The expected count with fresh errors was 220.57. Of the original 274, an expected 80.26 moved inside, while 26.83 of the remaining 482 moved outside. The observed excess was 7.07 percentage points pooled and 8.65 points with equal passage weights. Omitting one passage at a time gave 6.61 to 10.47 points with equal weights. With exact bearings at measurement time the corresponding excesses were 5.85 and 7.46 points, with an omission range of 5.17 to 9.02 points.

The measured point still matters. Excluding the [one recording with large unshifted distances](PROJECTION_DISPLAY_REFERENCE.md) left 567 original warnings. Their observed and expected fractions with measured bearings were 14.99% and 5.58%. This sensitivity check removes 189 warning windows after examining their errors. It cannot be used to screen a new recording.

The warning decisions never changed in this calculation. A fresh report might project outside the image or change the decision if passed through the full procedure. The expected counts describe only the distance calculation on the original sample. They cannot establish a second source of evidence in the field or explain the cause of an individual warning.

## Verification and reproduction

~~~powershell
python -B -m unittest airwatch.test_projection_display_redraw
python -B -m airwatch.projection_display_redraw_study Results/display-uncertainty.sqlite Results/projection-anchors.sqlite Results/report-projection.sqlite Results/pixel-clock.sqlite Results/display-redraw.sqlite Results/projection_display_redraw.csv --until YYYY-MM-DDTHH:MM:SS+00:00
~~~

The second command requires matching private inputs, fresh output paths and a future UTC cutoff. The local archive retains matched distances, standard deviations, noiseless projections and probabilities at every scheduled window. The public file reports both trackers, four timing conditions and the one recording omission. The difference is observed minus expected in percentage points. The expected exits and entries refer to leaving and entering the set of distances outside the limits.

A separate calculation reconstructed bearings from the pixel planes and interpolated positions, propagated independent innovations across the four receipt times and integrated the normal density numerically using 80-point Gauss–Legendre quadrature. It checked 126,720 scheduled windows including all 89,165 usable outcomes and 1,134 numerical summary fields across the two trackers and four age conditions.
