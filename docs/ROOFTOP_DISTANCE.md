# Signed distance at the first rooftop warning

This is a proposed measurement procedure for [Section VI-D](../paper/manuscript.pdf#page=12). All examples below are constructed. The procedure separates a measurement that can be made from video and a report stream from two comparisons that require additional information.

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
\left\lvert e_\perp-F(\tilde{\mathbf r}-\mathbf c)\right\rvert\leq \frac{\sum_i \rho_i}{L}.
$$

Each normal has unit length, so this statement requires no independence between the errors. It requires simultaneous bounds, which marginal standard deviations do not supply. It does not cover uncertainty in the observed axis itself. Withhold the absolute error comparison if the reference record, timing limits or independent association are missing. No independent rooftop trajectory is available here.

## Scoring a bounded reference

Keep every first warning, including a warning also present in the control. The [paired replay](PROJECTION_NORMAL_CONTROL.md) illustrates the bias that can result from removing these observations. Freeze the view, association, cutoff, measured component and membership of the pairs before opening the independent reference.

For each defined estimate, compute the interval $[l,u]$ for **estimation error** using the simultaneous reference bounds above. Use the same descriptive tolerance of 5 m as in the simulation. The [scoring functions](../airwatch/rooftop_reference.py) make the following distinctions.

* **Within** requires $l\geq-5$ and $u\leq5$. Equality counts.
* **Outside** requires $u<-5$ or $l>5$. An interval such as $[5,7]$ m still includes an admissible value and remains unresolved.
* **Unresolved** covers all other intervals. Count these separately with and without a positive reference radius. When all radii are zero, a numerical enclosure may still straddle a boundary. A positive radius can coexist with numerical uncertainty.
* **Missing reference** applies if even one required pair lacks an independently timed and registered position or a defensible bound. Never drop a pair, change the warning time or fill the gap with a report position. A malformed record is an input error.

An unavailable estimate is a separate outcome. A zero denominator gives no fraction. A mean, median or confidence level for the reference error cannot replace simultaneous bounds. No assumption of independence is needed for the following counts.

For one stream, let $N$ be scheduled optical entries, $W$ first warnings, $M$ defined estimates and $R$ estimates with complete references. If $A$ estimates are within tolerance and $B$ are outside, then $A+B\leq R\leq M\leq W\leq N$. The number of defined estimates within tolerance lies between $A$ and $M-B$. All missing or unresolved references could conceal errors, or all could be within tolerance. Dependencies between the references can narrow these outer bounds.

Divide both counts by $N$ for the joint outcome of a warning, a measurement and an error within tolerance. Divide by $W$ for the fraction of first warnings yielding such a measurement and by $M$ for the fraction among defined estimates. On the subset with complete references use $A/R$ and $(R-B)/R$. Report the counts and denominators together. These are bounds on a recorded sample, conditional on the camera geometry, observed axes and association. They do not predict performance on new flights.

**Constructed check.** Eight entries yield six warnings, five defined estimates and four complete references. Two estimates are within tolerance, one is outside, one is unresolved and one lacks a reference. The possible count is two through four over the eight entries, six warnings or five estimates. Among the four complete references the possible count is two through three. The warning without an estimate cannot contribute a success under any of these definitions.

    python -B -S -m unittest airwatch.test_rooftop_reference

The [checks](../airwatch/test_rooftop_reference.py) enumerate all 625 assignments of the five outcomes to four estimates, including the two kinds of unresolved interval. They compare the bounds with every completion of the unknown outcomes. These examples use no field observations.

The [simulation sensitivity analysis](PROJECTION_REFERENCE_PRECISION.md) asks how often a reference would establish both the 5 m criterion and an advantage over zero. Its comparison over all possible centers is a design calculation. For a known center in the field use the documented bound once.

## Compare the measurement with zero

The comparison uses the same uncertain target for both estimates. Let $D$ be the signed measurement and let $e$ be its error relative to the report discrepancy at the represented epochs. The target is $D-e$. The difference between the squared error of zero and that of the measurement is

$$
(D-e)^2-e^2 = D(D-2e).
$$

A positive value favors the measurement. Evaluate this expression over the error interval from the **recorded** reference. The reference radii already enter the interval. Use them once. The wider union in the [simulated sensitivity calculation](PROJECTION_REFERENCE_PRECISION.md) asks what conclusions would hold before observing the centers.

The numerical calculation encloses $D$ in $[a,b]$ and $e$ in $[l,u]$. If $a>0$, the measurement is closer throughout when $a>2u$. If $b<0$, it is closer throughout when $b<2l$. Reversing the comparison requires $b<2l$ for a positive measurement or $a>2u$ for a negative one. A measurement identically zero ties zero. An exact point on the bisector also gives a tie. Otherwise, when equality or a change of ranking is possible, record the comparison as unresolved. Treating the numerical enclosures as a rectangle can widen these limits.

For example, a measurement of $-25$ m and an error interval of $[-12,-8]$ m put the target between $-17$ and $-13$ m. The measurement is closer than zero throughout, although the measurement error exceeds 5 m throughout. Conversely, for $D=10$ m and $e$ in $[5,6]$ m, equality at 5 m prevents a strict decision for zero. No admissible value favors the measurement.

Report the number of strict wins and the number that also meet the 5 m tolerance. For the lower count require the criterion throughout. For the upper count test whether a strict win is possible anywhere. For the joint upper count, first intersect the error interval with $[-5,5]$ m and then test for a possible win on the intersection. Counting separate successes and taking the smaller total need not give the joint count.

Retain an incomplete reference as missing. It contributes no confirmed win and may still conceal one unless the estimate is exactly zero. A missing measurement cannot contribute to either count. The [checks](../airwatch/test_rooftop_ranking.py) compare the interval decisions with direct absolute errors on 1,848 constructed combinations. They include both signs, thresholds, exact ties and intervals crossing zero.

    python -B -S -m unittest airwatch.test_rooftop_ranking

## A sign check

Consider two northward bearings with the same horizontal direction. Both original reports lie 30 m west of the rays. The original measurement is +30 m. Adding 25 m east changes it by −25 m to +5 m. Now suppose an independent reference places the aircraft 2 m east of each ray. The displaced report is then 7 m west of the reference. The estimation error is $5-7=-2$ m. Reference radii of 1 m and 3 m widen the error bounds to $[-4,0]$ m. No reference positions were needed to measure +5 m.

## Read the pilot output

Run the [version 4 comparison](../airwatch/rooftop_paired.py) below. Its inputs describe one artificial encounter. Real observations and identifying information must stay in the private analysis.

    python -B -S -m airwatch.rooftop_paired docs/examples/synthetic_rooftop_v2.json docs/examples/synthetic_timing_sources.json docs/examples/synthetic_rooftop_projection.json --landmarks docs/examples/synthetic_rooftop_landmarks.json

Read **paired**, the split, **first_sign**, the stream name, then **transverse**. Check the screen, survey and warning counts before interpreting the result. The command keeps only counts in fixed categories. A separate disclosure review is still needed for small groups.

* **available** counts first warnings with a defined component. Together with the two **missing** categories, vertical rays and an unresolved horizontal axis, it accounts for every first warning. Entries with no usable window and usable entries without a warning stay outside this denominator.
* **measured_m** counts the signed estimates. The suffixes 1 through 4 give absolute magnitudes in (0, 5], (5, 10], (10, 25] and above 25 m. A negative or positive prefix gives the sign. Exact zero has its own category. An arithmetic interval crossing a boundary contributes to **boundary**. These are counts of measurements, not counts of errors.
* **imposed_change_m** uses the same bins for the known change on the displaced stream's own pairs. The fixed and varying counts together sum to **available**. The original reports have no such field. Without `--references` the command gives no accuracy estimate.

### Constructed example

| Stream | First warning | Pairs through warning | Measured (m) | Imposed change (m) |
|---|---:|---:|---:|---:|
| Original | 10 s | 5 | +9.96 | — |
| Forward | 6 s | 3 | −24.94 | −24.94 |
| Rightward | Quiet | — | — | — |

The numbers in the table are calculated from the public artificial inputs and rounded here for illustration. The command counts one positive observation in bin 2 for the original and one negative observation in bin 3 for the forward copy. The unshifted reports agree with the first three anchors, so the imposed change and the measurement coincide on these three pairs. At the original warning two later pairs contribute. Subtracting +9.96 m from −24.94 m would compare different observations.

The [integration tests](../airwatch/test_rooftop_warning.py) independently reconstruct the angles from the camera intrinsics. They also move the original reports 50 m west, reversing the sign of the measured distance on the forward copy while keeping the imposed change negative. Later data cannot alter an earlier measurement on the same screened pairs. Missing course does not suppress the original estimate. Coincident rays can prevent the vector fit while leaving the signed component available.

    python -B -S -m unittest airwatch.test_rooftop_warning airwatch.test_rooftop_projection

## Review against independent positions

The optional fifth file is read only after every split has been scored. The [command](../airwatch/rooftop_paired.py) requires a version 4 comparison and the independent landmark check. A split conflict suppresses the paired results and leaves the reference file unopened. The [review](../airwatch/rooftop_reference.py) uses the frozen observations and the screened position epochs. It cannot change a track, a warning or a measurement.

    python -B -S -m airwatch.rooftop_paired docs/examples/synthetic_rooftop_v2.json docs/examples/synthetic_timing_sources.json docs/examples/synthetic_rooftop_projection.json --landmarks docs/examples/synthetic_rooftop_landmarks.json --references docs/examples/synthetic_rooftop_reference.json

Read **paired**, the split, **reference_accuracy**, then the stream. Each stream has five outcome counts, the count of warnings without a measurement, and [limits with four denominators](#scoring-a-bounded-reference). The output contains no trajectories. Keep even the counts private until disclosure review.

Under **closer_than_zero**, the six counts distinguish strict wins by the measurement or by zero, exact ties, unresolved rankings with or without a positive radius, and missing references. **within_and_closer** gives the joint count limits. Both retain all four denominators. A zero denominator yields no fraction.

The [constructed file](examples/synthetic_rooftop_reference.json) describes a point moving east at 25 m/s. At time $t$ seconds after entry, its coordinates in meters are $(273.5+25t,5020)$. Each reference center is evaluated at the midpoint of a 20 ms interval. Movement during the half interval accounts for 0.25 m of an illustrative 1 m radius. This is an example of a stipulated bound, not an instrument specification.

At the 6 s forward warning the three observations give an error interval of [−1.998, 0.003] m, rounded outward. At the 10 s control warning the five observations give [7.961, 9.962] m. Thus one estimate is within tolerance and the other is outside. The rightward stream has one scheduled entry and no warning. Omitting the sixth slot leaves the forward result intact. The original warning and measurement stand, but their accuracy can no longer be assessed.

The measured forward component of −24.94 m is closer than zero throughout the first interval. Zero is closer than the original measurement of +9.96 m throughout the second. The joint counts per scheduled entry are therefore one of one forward and zero of one for both the original and the rightward streams. The rightward fraction per warning is undefined.

### Prepare a private file

1. Use version 1 with a list of entries. Record the private recording, flight and aircraft labels and the exact entry time in microseconds from the frozen manifest. Omit an entry when identity or reference provenance cannot be established. Do not copy the report trajectory into the reference.
2. Name the independent source and the physical point on the aircraft. Document association, position and timing evidence, registration to the surveyed frame, and the basis for simultaneous uncertainty bounds. Mark each corresponding declaration true only when established. A declaration records the reviewer's decision. Software cannot verify physical independence.
3. Keep twelve ordered slots. For each supplied position, give the selected report key and both endpoints of its screened position epoch in microseconds. Receipt time, the epoch midpoint alone and the exposure time are not interchangeable with that interval. Supply east and north in meters and a nonnegative horizontal radius valid over the entire interval.
4. Use `null` for a missing position, an unqualified slot or an unsupported bound. An empty entry list marks all measurements as lacking references. Unknown entries, inconsistent labels, duplicate entries, unconfirmed declarations and mismatched slots invalidate the file, even for supplied slots after the last warning. Correct the records before interpreting the comparison.

The [integration checks](../airwatch/test_rooftop_review.py) change the position, radius and availability of the reference. They verify the unchanged warning record and independently reconstruct the two error intervals from pixel coordinates.

    python -B -S -m unittest airwatch.test_rooftop_review

## Reproduce the checks

    python -B -S -m unittest airwatch.test_rooftop_distance

The [tests](../airwatch/test_rooftop_distance.py) cover the example, camera rotation, parallel and opposed bearings, a changing shift, a vertical ray and an attainable reference bound. Two tilted cameras and 2 through 12 pairs give 176 additional constructed sets. In every set, an independent calculation from the original world directions at 80-digit precision fell within the computed interval.

The implementation encloses irrational square roots between adjacent multiples of $10^{-30}$ and keeps rational roots exact. Endpoints propagate through the sum and normalization. A result that straddles a reporting boundary stays unresolved. These bounds describe arithmetic on parsed coordinates. They say nothing about physical precision. The separate reference radii above must come from the measurement procedure.
