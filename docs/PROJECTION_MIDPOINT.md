# Which exposure is closer when the report time falls between frames?

**The 13,613 tied requests used 1,491 distinct exposure pairs.** At the requested time the later image was closer on average on every passage. At the simulated measurement time, with equal weight per pair, six of nine passages favored the later image. When reports were 100 ms older all nine favored the earlier image.

[Plan](PROJECTION_MIDPOINT_PLAN.md) · [Aggregate data](metrics/projection_midpoint.csv) · [Calculation](../airwatch/projection_midpoint.py) · [Replay](../airwatch/projection_midpoint_study.py) · [Tests](../airwatch/test_projection_midpoint.py)

## Repeated observations

We used the [Guarded midpoint requests](PROJECTION_INTERPOLATE_ERROR.md) from 40 recordings with a selected track. A pair comprises two frame indices in a single recording. Of the 1,491 pairs, 203 appeared once and 1,288 appeared more than once. One pair appeared as many as 23 times. Each occurrence had the same image points and requested time. The simulated position could have been sampled at a different time on each occurrence.

The table reports mean distance to the earlier point minus mean distance to the later point. Positive values favor the later exposure. Distances are in pixels multiplied by 1,000 and divided by focal length in pixels. Pair weighting averages occurrences within a pair first. Passage weighting averages these pair means within a passage before averaging passages.

| Reference | Each request | Each pair | Each passage | Omit one passage, equal passage weights |
|---|---:|---:|---:|---:|
| Requested time | +0.04829 | +0.04864 | +0.06270 | +0.05239 to +0.06984 |
| Original measurement time | +0.00965 | +0.00279 | +0.00102 | −0.00203 to +0.00559 |
| Measurement 100 ms earlier | −0.06730 | −0.05753 | −0.06694 | −0.07347 to −0.05905 |

Under the original timing model, the small difference at measurement time changed sign on single omissions with equal passage weights. The corresponding pooled range remained positive (+0.00211 to +0.02059). Distinct pairs can share frames and the tracker uses recent image history. Neither weighting makes pairs independent.

## Why the preference changes

Write $m$ for the midpoint of the two measured points, $h$ for half their displacement from earlier to later and $q$ for the projected aircraft origin at the requested time. For a projected position $p$ at the epoch being scored, let $B$ be the sum of its distances to the two points. The difference of squared distances is $4(p-m)\cdot h$. Dividing by $B$ gives the distance difference

$$
D=\frac{4(q-m)\cdot h}{B}+\frac{4(p-q)\cdot h}{B}.
$$

Both terms are zero when both distances vanish. The first measures the component due to the optical midpoint's offset from the requested position. The second measures the effect of motion between request and measurement. The denominator depends on both distances, so the first contribution can change even when the images do not.

With equal passage weights, the two terms averaged +0.05415 and −0.05312 at the original measurement time. With 100 ms of added age they averaged +0.05602 and −0.12295. The motion contribution more than offset the first term in the older stream.

| Closer at original measurement | Earlier closer with added age | Later closer with added age |
|---|---:|---:|
| Earlier | 5,626 | 46 |
| Later | 4,813 | 3,128 |

The table counts requests. None tied in distance within $10^{-9}$, although each was equidistant in time from its exposures at the query. Choosing the closer image would require knowing the reference position. These calculations cannot calibrate a camera clock or separate optical tracking bias from aircraft association error. The [primary warning rule](PROJECTION_FRAME_TIE.md) remains unchanged.

## Verification

~~~powershell
python -B -m unittest airwatch.test_projection_midpoint
python -B -m airwatch.projection_midpoint_study Results/projection-interpolate-error.sqlite Results/projection-interpolate.sqlite Results/projection-midpoint.sqlite Results/projection_midpoint.csv --until YYYY-MM-DDTHH:MM:SS+00:00
~~~

Replay requires compatible private archives, fresh output paths and a future UTC deadline. The local archive links each request to its recording, frames, scheduled receipt, timing draw, reference epochs and contributions. The public rows report three weighting schemes at three epochs. The transition counts always refer to the same requests. Passage signs use the indicated weighting within each passage. Omission limits describe the observed passages.

An independent search of the exposure times, followed by projection of the interpolated simulator coordinates, recovered all 13,613 pair assignments and 279 published numerical entries. The largest absolute difference in any component was below $10^{-12}$ scaled units.
