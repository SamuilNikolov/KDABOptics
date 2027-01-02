# Direction at the first warning in the rooftop replay

This protocol specifies an offline check for Section VI-D of the [working paper](../paper/manuscript.pdf). It uses the [constructed camera and report sequence](ROOFTOP_PROJECTION.md). It adds no field observations. A displacement added to a copy of a report is known. The position error in the original report remains unknown.

## What the observer receives

Freeze the optical entry, calibration, selected track, correspondence and [frame assignments](ROOFTOP_TRACK.md) before comparing positions. Preserve the [timestamp screen](ROOFTOP_SOURCES.md), the [survey check](ROOFTOP_PROJECTION.md#checking-the-fixed-pose) and independent identity review. Run the existing [version 4 comparison](ROOFTOP_PROJECTION.md) once. Use its control, forward and rightward streams separately. Changing a shift can change visibility. Never substitute the control mask for the mask of a displaced stream.

The windows close at 6, 10 and 14 s after optical entry. In each stream stop at the first window with at least two valid pairs and a [score](ROOFTOP_SCORE.md) of five or more. Retain every contributing pair through that window, including a single usable pair in an earlier window that could not itself warn. Calculate a horizontal fit from the displaced stream alone. The solver receives the measured rays and corresponding report locations. It receives no original position, course, imposed shift, targeting label or later position as a separate input.

This cutoff applies to the fit on a screened recording. Offline validation can use later calibration checks and neighboring timestamps. For example, an update received just after a window closes could fall inside it under the documented receipt uncertainty and change the slot selection. Do not equate window close with the time a live system could issue a decision. A fixed nearest frame also does not certify stability of the warning over admissible times.

## Reconstruct the horizontal estimate

Use the camera center and axes of the two projections. With the rows of $R$ equal to the camera right, down and forward axes, solve for a ray proportional to

$$
R^{-1}(u-u_0,\ v-v_0,\ f)^\mathsf{T}.
$$

Let $(h_E,h_N)$ be its horizontal components. A vertical ray supplies no horizontal bearing. If any contributing ray is vertical, retain the warning but withhold this fit. Otherwise set $\mathbf n=(h_N,-h_E)^\mathsf{T}$ and $P=\mathbf n\mathbf n^\mathsf{T}/(\mathbf n^\mathsf{T}\mathbf n)$. The contribution from a report with horizontal coordinates $\mathbf p_i$ is $P_i(\mathbf p_i-\mathbf c)$, where $\mathbf c$ is the horizontal camera position.

$$
H=\sum_i P_i,\qquad
\widehat{\mathbf d}=H^{-1}\sum_i P_i(\mathbf p_i-\mathbf c).
$$

This is the unit-normal least-squares fit of Section IV-E before any reversal for approach or recession. Use the same numerical rank cutoff as the [simulation](../airwatch/projection_vector.py). For $m$ pairs set $q=(\max(2,m)2^{-52})^2$. The fit requires

$$
\det(H)(1+q)^2 > q\,\mathrm{tr}(H)^2.
$$

Indeed the ratio of the smaller to the larger eigenvalue of $H$ is the squared singular value ratio of the design. For that ratio $r$ the determinant divided by the squared trace is $r/(1+r)^2$, increasing on $[0,1]$. This form allows a comparison on fractions without subtracting nearly equal eigenvalues. Passing a numerical rank test says little about physical precision.

## Score only after fitting

Compare the one fitted vector with the shifts actually imposed on the included reports. A fixed shift has one sign test, $\widehat{\mathbf d}^\mathsf{T}\mathbf s>0$. Equality is a failure of this strict test. When the shifts vary, keep a separate diagnostic. Count whether every dot product is positive, none is positive, or only some are positive. Split fixed and varying cases by exact agreement of the applied vectors. Never count the varying cases as trials of the fixed-displacement model. A changing reported course can change this comparison even when the magnitude of the applied shift remains 25 m.

An exact change of the estimate under a fixed shift on the same rays follows algebraically. Subtracting the control fit would recover the imposed vector even if both absolute estimates were poor. Score the displaced fit directly. Never use the difference between fits as evidence of accuracy. Changing course, changed membership or unknown original error precludes interpreting this as a measurement of aircraft position. No result here identifies the cause of a discrepancy.

## What to count

Retain every optical entry once per direction. Count radio-only events separately. Keep unresolved associations, failed screening and inadequate track support visible. Split absent coverage from a usable but quiet replay. Count first warnings by window close and number of pairs available to the fit. Report vertical and deficient-rank failures even when the score produced a warning. Keep fixed positive, fixed nonpositive and the three varying outcomes separate.

Use two denominators for the count of warnings with a positive sign under a fixed shift. Divide first by all scheduled entries and then by all entries with a warning under that displacement rule, including any without a fixed, usable fit. Give the fixed-fit denominator separately. Label the first two as joint outcomes whenever courses vary. Return an undefined rate for an empty denominator. Show the original warning count and its order relative to each first warning. An earlier or simultaneous control warning does not remove a replay. Only a separate comparison on matching slots can establish a gain.

Summarize by split. Give equal-flight and equal-session means for the scheduled outcome alongside the pooled rate. Keep only aggregate counts, fixed categories and rates in the command output. Retain private audit inputs locally and apply a separate disclosure review before releasing small groups.

## Reproduce the estimator checks

The [horizontal fit](../airwatch/rooftop_first_sign.py) uses the inverse of the declared camera axes. The common determinant cancels when the horizontal normal is normalized. This handles rounded axes accepted by the [projection check](ROOFTOP_PROJECTION.md) without treating the transpose as an exact inverse.

Run the [hand examples](../airwatch/test_rooftop_first_sign.py) with the standard library. The second command also requires NumPy and compares the same calculation with the [simulation estimator](../airwatch/projection_vector.py).

    python -B -S -m unittest airwatch.test_rooftop_first_sign
    python -B -m unittest airwatch.test_rooftop_first_sign_numeric

The exact test uses two symmetric rays whose singular value ratio is the magnitude of their horizontal slope. It checks half the numerical cutoff, equality and twice the cutoff. Only the last fit qualifies. The [numerical comparison](../airwatch/test_rooftop_first_sign_numeric.py) uses two cameras, eleven pair counts from 2 through 12 and eight generated prefixes per combination. Both horizontal components agreed within $10^{-9}$ m in all 176 constructed prefixes. The smaller singular value exceeded 0.1 throughout this comparison. The error limit tests agreement between calculations on artificial inputs. It gives no bound on a measured position.

In the original-error example the control fit is 30 m west. Adding 25 m east to each position yields a fit 5 m west. The change between fits is exactly the imposed shift, yet the displaced fit fails the positive sign check. The original observation error would be unknown on the roof.

## Acceptance checks

* In the constructed eastbound passage the first three original projections coincide with the anchors. The forward copy adds 40 horizontal pixels at focal length 8,000 pixels, so the first score is exactly five. The horizontal estimate must be 25 m east and zero north at 6 s. The control first warns at 10 s and the rightward copy stays quiet.
* Hold all screened pairs through the first warning fixed. Change later positions, courses, masks and scores consistently. The first fit, its sign and its pair count must be unchanged. Check earlier isolated pairs, missing courses, visibility changes and independently unresolved entries.
* Compare exact calculations with hand solutions for differing ray scales, a rotated camera, a vertical ray, parallel rays, a nearly singular configuration, a nonzero original error and a changing course. Check both sides of the numerical rank cutoff and a zero dot product.
* Reconcile all categories, onset counts and denominators with the existing window decisions. Keep empty groups and zero denominators distinct. Test the public example, prior file versions and redaction on invalid input.
