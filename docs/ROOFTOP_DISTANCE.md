# Signed distance at the first rooftop warning

This is a proposed measurement procedure for [Section VI-D](../paper/manuscript.pdf#page=11). All examples below are constructed. The procedure separates a measurement that can be made from video and a report stream from two comparisons that require additional information.

## Freeze the observations

Use the [independently selected track](ROOFTOP_TRACK.md), documented time bounds, surveyed camera and identity review from the [field protocol](ROOFTOP_VALIDATION.md). Keep the original warning rule. For each stream separately, stop at its [first warning](ROOFTOP_FIRST_SIGN.md) and include all valid pairs through that window, including earlier isolated pairs. A later change of course or a later warning in another stream cannot add observations to this set. Screening of the recording can still depend on later calibration checks.

Measure the original reports even if no reported course is available. The copies shifted forward or right use the course for each retained report. A change in projected visibility may change the pairs or the cutoff. The following calculations condition on the pairs in one stream. They never substitute observations from another stream.

## What the camera and reports supply

Use east and north coordinates in meters. Write $\mathbf p_i$ for a reported position, $\mathbf c$ for the horizontal camera location and $\mathbf b_i$ for the horizontal unit bearing from the measured pixel. Rotate the bearing counterclockwise, $\mathbf a_i=(-b_{N,i},b_{E,i})$. Let $L=\|\sum_i\mathbf b_i\|$. On these observations define the linear function

$$
F(\mathbf v)=\frac{1}{L}\sum_i \mathbf a_i^\mathsf{T}\mathbf v_i.
$$

The [measurement](../airwatch/rooftop_distance.py) is $\hat d_\perp=F(\mathbf p-\mathbf c)$. The sign agrees with [Section IV-E](../paper/manuscript.pdf#page=4). For a camera looking north, an eastward offset is negative. The estimator has no input for course, unshifted positions in a displaced replay, displacement direction, reference positions or the warning outcome of any other stream.

Record $L$ and the pair count with the signed result in the private analysis. Coincident bearings give a valid component even when a two-dimensional fit fails. Withhold the estimate for a vertical ray or when the sum of bearings cannot be distinguished from zero. Keep the warning. A small positive $L$ can greatly amplify uncertainty.

## What a shifted copy supplies

After estimation, the known change on precisely these pairs is $F(\mathbf h)$, where $\mathbf h_i$ is the shift applied to report $i$. For a constant shift this reduces to its projection onto the normal to the mean bearing. For a varying course report the weighted sum separately, since it need not represent a single translation. Two opposing shifts can cancel.

Do not infer accuracy by recovering the imposed change. The identity follows from linearity even for a wrong image point. A difference between estimates at two independently selected warnings need not equal this change. Original reports may already disagree with the observed aircraft.

## What independent reference positions supply

Before obtaining reference positions, specify the aircraft reference point and the epoch to be tested. For this comparison use **the position epoch represented by each report**. An exposure-time position is a different target when the times differ. Preserve the observed rays and the order of the pairs.

Let $\mathbf r_i$ be the true horizontal location of the chosen point at the report epoch. The target component of report error is $F(\mathbf p-\mathbf r)$. Subtracting it from the measurement gives

$$
e_\perp=\hat d_\perp-F(\mathbf p-\mathbf r)=F(\mathbf r-\mathbf c).
$$

Thus the estimation error on fixed pairs can be evaluated directly from the reference positions and observed bearings. It can reflect timing, camera calibration, a poor anchor or an incorrect association. A nonzero value does not identify a cause. This calculation assesses one component on the observed axes. It provides no estimate of the missing component along the line of sight.

For independently timed reference positions $\tilde{\mathbf r}_i$, document a horizontal error radius $\rho_i$ in meters for each pair. The radius must include time alignment, interpolation, point registration and position uncertainty in the common frame. If only a speed bound $v_i$ and a time bound $\delta_i$ are available for the temporal term, include $v_i\delta_i$ with the other bounds. With the camera and observed axes fixed, the triangle inequality gives

$$
|e_\perp-F(\tilde{\mathbf r}-\mathbf c)|\leq \frac{\sum_i \rho_i}{L}.
$$

Each normal has unit length, so this statement requires no independence between the errors. It requires simultaneous bounds, which marginal standard deviations do not supply. It does not cover uncertainty in the observed axis itself. Withhold the absolute error comparison if the reference record, timing limits or independent association are missing. No independent rooftop trajectory is available here.

## A sign check

Consider two northward bearings with the same horizontal direction. Both original reports lie 30 m west of the rays. The original measurement is +30 m. Adding 25 m east changes it by −25 m to +5 m. Now suppose an independent reference places the aircraft 2 m east of each ray. The displaced report is then 7 m west of the reference. The estimation error is $5-7=-2$ m. Reference radii of 1 m and 3 m widen the error bounds to $[-4,0]$ m. No reference positions were needed to measure +5 m.

## Reproduce the checks

    python -B -S -m unittest airwatch.test_rooftop_distance

The [tests](../airwatch/test_rooftop_distance.py) cover the example, camera rotation, parallel and opposed bearings, a changing shift, a vertical ray and an attainable reference bound. Two tilted cameras and 2 through 12 pairs give 176 additional constructed sets. In every set, an independent calculation from the original world directions at 80-digit precision fell within the computed interval.

The implementation encloses irrational square roots between adjacent multiples of $10^{-30}$ and keeps rational roots exact. Endpoints propagate through the sum and normalization. A result that straddles a reporting boundary stays unresolved. These bounds describe arithmetic on parsed coordinates. They say nothing about physical precision. The separate reference radii above must come from the measurement procedure.
