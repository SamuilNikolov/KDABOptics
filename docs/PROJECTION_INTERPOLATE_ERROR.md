# Image interpolation and the time of the reported position

**Interpolation reduced mean error at the requested time from 0.718 to 0.701. At the simulated measurement time, the reduction was only 0.005. When the reports were 100 ms older than in the original simulation, interpolation increased the mean error by 0.017.** All three comparisons use the same 25,081 requests between two recorded observations.

[Plan](PROJECTION_INTERPOLATE_ERROR_PLAN.md) · [60 aggregate rows](metrics/projection_interpolate_error.csv) · [Error calculation](../airwatch/projection_interpolate_error.py) · [Archive replay](../airwatch/projection_interpolate_error_study.py) · [Tests](../airwatch/test_projection_interpolate_error.py)

## Which position is the reference?

The camera track and [choice of exposures](PROJECTION_INTERPOLATE.md) were fixed before scoring. The requested time equals receipt time less the estimated report age. The simulated measurement time is when the position was sampled, including jitter. For each of these times we linearly interpolated the 10 Hz simulator coordinates and projected the aircraft origin into the image. We measured the distance from that projection to the optical point in pixels, multiplied by 1,000 and divided by focal length in pixels. The reference excludes report position noise. This is a per-report localization error. The warning statistic instead averages signed residual vectors across a window before taking their norm.

Of 63,360 scheduled report slots per stream, 10,025 were lost, 14,643 lacked a selected track and 869 lacked a nearby observation. A further 360 offered only one side of the bracket. Using the nearest image on those requests would raise coverage from 37,463 to 37,823. Neither reference lay outside the image on the 37,463 supported requests. On 12,382 exact matches all three methods use the same point. The remaining 25,081 comprised 13,613 midpoints and 11,468 asymmetric brackets, with each exposure within 50 ms.

## Paired errors between exposures

The first two rules use the nearest exposure and differ only on ties. The third interpolates the measured pixel coordinates. An earlier measurement does not change the requested time, so the first three rows apply to both streams. The final two columns count changes from the earlier convention with an absolute tolerance of $10^{-9}$.

| Reference | Rule | Mean | Median | 90th percentile | Lower | Higher |
|---|---|---:|---:|---:|---:|---:|
| Requested time | Earlier | 0.7183 | 0.2965 | 0.7754 | 0 | 0 |
| | Later | 0.6921 | 0.2651 | 0.8093 | 10,276 | 3,337 |
| | Interpolate | 0.7012 | 0.2757 | 0.8177 | 16,560 | 8,521 |
| Measurement, original | Earlier | 0.7722 | 0.3702 | 0.8814 | 0 | 0 |
| | Later | 0.7670 | 0.3566 | 0.8795 | 7,941 | 5,672 |
| | Interpolate | 0.7675 | 0.3590 | 0.8767 | 13,603 | 11,478 |
| Measurement, 100 ms older | Earlier | 0.8295 | 0.4242 | 0.9671 | 0 | 0 |
| | Later | 0.8661 | 0.4651 | 1.0065 | 3,174 | 10,439 |
| | Interpolate | 0.8461 | 0.4446 | 0.9840 | 9,052 | 16,029 |

Interpolation reduced the median at the requested time while increasing the 90th percentile. The later convention had the smallest mean at that time. The [midpoint analysis](PROJECTION_MIDPOINT.md) repeats this comparison with equal weight per distinct exposure pair. The 11,468 asymmetric brackets gave identical results for the two nearest-exposure rules. Interpolation changed mean error at measurement time by only +0.0008 on those brackets in the original stream. On midpoints the corresponding change was −0.0094 and became +0.0303 with 100 ms of added age.

For example, consider measurements at 0 and 8 pixels on a line and a request halfway between them. At constant image velocity interpolation gives 4 pixels at the request. If the reported position was actually sampled at the earlier exposure, the same interpolation incurs a four-pixel error relative to that position. The example assumes exact optical measurements. Real anchor errors can either offset or compound an error in time.

## Sensitivity to passage weighting

Each row gives the mean paired change for interpolation minus earlier selection on the 25,081 nonexact requests. For equal weights we first averaged over all eligible requests within each passage. The last column gives the range after omitting one of the nine passages at a time.

| Reference | Pooled | Equal passage weights | Omission range |
|---|---:|---:|---:|
| Requested time | −0.01709 | −0.02469 | −0.02719 to −0.02105 |
| Measurement, original | −0.00474 | −0.00746 | −0.00906 to −0.00598 |
| Measurement, 100 ms older | +0.01652 | +0.02059 | +0.01883 to +0.02283 |

The signs persisted on single omissions. The same images recur across simulated reports. These ranges describe the panel and do not give independent flight counts or confidence limits. We retained the original nearest-exposure rule in the paper. These comparisons cannot estimate an unknown delay from the images.

## Reproduction and verification

~~~powershell
python -B -m unittest airwatch.test_projection_interpolate_error
python -B -m airwatch.projection_interpolate_error_study Results/projection-interpolate.sqlite Results/pixel-clock.sqlite Results/report-projection.sqlite Results/projection-terms.sqlite Results/vectors.sqlite Results/projection-interpolate-error.sqlite Results/projection_interpolate_error.csv --until YYYY-MM-DDTHH:MM:SS+00:00
~~~

The second command requires matching private inputs, fresh outputs and a future UTC deadline. The local archive retains the signed reference-minus-observation vectors, both epochs, eligibility, image boundaries and links to the original exposure indices and interpolation weights. The replay verifies the projected measurement position against the noise-corrected simulation and reproduces the combined optical and motion terms in the [original decomposition](PROJECTION_TERMS.md) on its report masks.

An independent calculation used the direct pinhole equations and separate trajectory interpolation. It checked 253,440 reference times, 760,320 vector positions including missing observations and 960 numerical summary entries. All finite vector components agreed within $10^{-12}$ scaled units. The public rows distinguish exact, midpoint and asymmetric (`other`) matches. The `interpolated` subset combines both nonexact groups, and `supported` includes exact matches as well. These subsets overlap.
