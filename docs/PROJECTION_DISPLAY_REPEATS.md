# A large signed distance is more frequent after an image warning

**On the same unshifted camera recordings, a nominal 95% limit for report error alone was exceeded in 13.02% of windows with an image warning and 4.54% of quiet windows, averaged over 64 repeats.** The difference was positive in every repeat. Even with perfect bearings in the distance calculation, the warnings and distances used the same noisy reports.

[Plan](PROJECTION_DISPLAY_REPEATS_PLAN.md) · [64 summary rows](metrics/projection_display_repeats.csv) · [Calculation](../airwatch/projection_display_repeats.py) · [Replay](../airwatch/projection_display_repeats_study.py) · [Tests](../airwatch/test_projection_display_repeats.py)

## What is repeated?

We reused the [64 panels of simulated reports](PROJECTION_REPEATS.md) for the 55 Guarded recordings. Each panel contained 96 histories of 12 scheduled receipts for each of nine passages. Each history was shared by all recordings of that passage. The simulated errors, losses and jitter differed between panels. The camera images, tracks and age estimates remained fixed. The original panel is shown separately.

The image warning used the tracked point and its original threshold. For the distance alone we supplied the true horizontal bearing at the position measurement time. We projected the simulated horizontal errors onto the normals of those bearings and took the magnitude of their mean over the original contributing reports. We compared it with the [two-sided 95% limit](PROJECTION_DISPLAY_UNCERTAINTY.md) calculated from the scheduled times and simulated error covariance. This removes optical and timing errors from the distance calculation while retaining their influence on the warning. A [fresh independent draw](PROJECTION_DISPLAY_REDRAW.md) in the distance calculation would give 5% outside in expectation at fixed membership.

## Shared age correction

| Quantity | Original | Mean of repeats | Sample SD | Minimum | Maximum |
|---|---:|---:|---:|---:|---:|
| Usable of 15,840 | 11,102 | 11,164.86 | 30.94 | 11,071 | 11,228 |
| Image warnings | 756 | 712.03 | 42.51 | 613 | 801 |
| Outside among all usable (%) | 4.60 | 5.08 | 0.51 | 3.81 | 6.20 |
| Outside among warnings (%) | 10.85 | 13.02 | 1.79 | 8.46 | 16.75 |
| Outside among quiet windows (%) | 4.15 | 4.54 | 0.54 | 3.18 | 5.69 |
| Warned minus quiet (percentage points) | 6.70 | 8.49 | 1.95 | 3.33 | 12.83 |

The original warning windows contributed 82 of the 511 distances outside the limits. Over the repeats the unselected fraction among all usable windows stayed near 5% on average. Restricting attention to warnings changed that fraction appreciably. Interpreting a large distance as independent confirmation would count some of the same evidence twice.

We first computed rates within each full panel, then summarized the 64 rates. The pooled difference averaged 8.49 percentage points. For a separate comparison we gave equal weight to each passage with both warned and quiet controls. Eight passages contributed in 27 repeats and all nine in 37. The mean paired difference was 10.27 points, ranging from 3.33 to 21.28. Omitting one contributing passage at a time gave differences from 2.28 to 24.19 points across all repeats and omissions. These ranges describe sensitivity on the available recordings. They provide no interval for a future flight.

## Added report age

When the target reports were an additional 100 ms old, the mean exceedance among warnings was 13.04%. The paired change averaged +0.02 percentage points and ranged from −2.34 to +2.28. The age conditions used the same random draws, each with its own image warnings. This comparison concerns the distance at the true measurement epoch. It cannot establish that age errors have little effect on [detection of a forward displacement](PROJECTION_AGE_PAIRS.md).

## Verification and reproduction

~~~powershell
python -B -m unittest airwatch.test_projection_display_repeats
python -B -m airwatch.projection_display_repeats_study Results/projection-repeats.sqlite Results/display-uncertainty.sqlite Results/report-projection.sqlite Results/pixel-clock.sqlite Results/vectors.sqlite Results/display-repeats.sqlite Results/projection_display_repeats.csv --until YYYY-MM-DDTHH:MM:SS+00:00
~~~

The second command requires matching private inputs, fresh output paths and a future UTC cutoff. The local archive retains absolute distances, standard deviations, missing windows and group counts linked to the archived report masks, seeds and decisions. A separate computation regenerated the errors from independent innovations using a triangular matrix, interpolated the trajectory, reconstructed the horizontal azimuths and summed lagged cosine terms for the variance. It verified 2,059,200 scheduled and 1,451,306 usable outcomes including the original panel and both timing conditions, and all 384 numerical summaries. Regression tests compare the original estimates and repeated support and warning counts with their parent studies.

The public file gives counts, rates in percent and differences in percentage points. The column `mcse` gives the sample standard deviation divided by eight. It measures the precision of the repeat mean conditional on the fixed recordings. The omission columns summarize each repeat's lowest and highest equally weighted rates or differences. Age contrasts for equal weights require all nine passages in both conditions throughout.
