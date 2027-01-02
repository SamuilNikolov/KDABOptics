# Does the uncertainty ellipse support the sign at the first warning?

The [first-warning comparison](PROJECTION_VECTOR_SCHEDULE.md) records which side of zero the point estimate falls on. Near-parallel bearings can leave a wide range of plausible displacements along the line of sight. A point estimate on the correct side can then give little evidence for the sign. We will apply the [report covariance calculation](PROJECTION_VECTOR_COVARIANCE.md) at the first warning, before any new changes to the estimates or threshold.

This exploratory plan follows inspection of the original first signs and the uncertainty calculation on complete unshifted encounters. Its purpose is to qualify the direction comparison in Section V-G of the [working paper](../paper/manuscript.pdf). The original study used nine simulated development passages. No fresh images or independent trajectories enter the calculation.

## Observations and decisions

Use the original 5,280 scheduled replays in each of three streams, the unshifted control and separate constant 25 m forward and rightward displacements. Keep the Guarded optical choice, shared report age estimate, disjoint four-receipt windows and threshold of five. Do not select or refit the optical track from the reports. Reuse the same timing, error draws, losses and report membership across streams. Verify the masks in all three streams against the archived memberships.

For each stream take its own first warning at 6, 10 or 14 s. Keep all valid pairs through that cutoff, including earlier isolated pairs. Use no later pairs. Retain separate counts of no usable window, usable observations without a warning, and a warning without a rank-two fit. Do not require a quiet control, a second direction to warn or complete coverage. Preserve control warnings in the displaced populations. Compare the warning states and raw sign totals with the published [joint frequencies](metrics/projection_vector_schedule.csv).

## Fix the estimate and vary the uncertainty model

Fit the constant horizontal vector by ordinary least squares as in Section IV-E. For unit bearing normals in the rows of $A$, signed distances $\mathbf z$ and $G=(A^\mathsf{T}A)^{-1}A^\mathsf{T}$, use $\hat{\mathbf d}=G\mathbf z$. Retain the [simulation rank criterion](../airwatch/projection_vector.py). Form $C=GKG^\mathsf{T}$ with $K_{ij}=9\rho^{|i-j|}\mathbf n_i^\mathsf{T}\mathbf n_j$ in square meters. The indices count seconds on the scheduled grid. Never compress gaps. Use the same estimate, pairs and warning under all three rules.

1. The primary calculation uses the simulated $\rho=0.9^5$ and the single-cutoff boundary $L=-2\log(0.05)$.
2. Keep the same covariance and use $L=-2\log(0.05/3)$ as a sensitivity check for three possible decision times. Keep the divisor at three even if a replay had fewer usable windows.
3. Set $\rho=0$ in the covariance calculation alone, retaining the single-cutoff boundary.

For a centered bivariate Gaussian error with known nonsingular covariance the squared standardized radius has tail probability $\exp(-L/2)$. At three prespecified times the union bound gives at most $3\exp(-L/2)$ for any exceedance if the marginal model holds at each time. This argument requires no independence between cutoffs. It does not give 95% coverage conditional on a warning or on a selected track. The model omits optical, timing, association and calibration errors. The test against simulated truth will check the resulting discrepancies empirically. No rule is proposed as an operational safety threshold.

## Score the ellipse after the decision

For a point $\mathbf x$, compute $D^2(\mathbf x)=(\hat{\mathbf d}-\mathbf x)^\mathsf{T}C^{-1}(\hat{\mathbf d}-\mathbf x)$ by solving the positive definite system. Count the origin as excluded only for $D^2(\mathbf 0)>L$. Do this for all three streams. In the control the origin is the imposed displacement. In a displaced stream also count exclusion of the actual applied vector $\mathbf s$.

Only the evaluator sees the imposed vector. For $\mathbf u=\mathbf s/\|\mathbf s\|$, the projection of the closed ellipse onto that axis is

$$
\left[\mathbf u^\mathsf{T}\hat{\mathbf d} - \sqrt{L\,\mathbf u^\mathsf{T}C\mathbf u},\quad
      \mathbf u^\mathsf{T}\hat{\mathbf d} + \sqrt{L\,\mathbf u^\mathsf{T}C\mathbf u}\right].
$$

This follows by projecting the image of the disk of radius $\sqrt L$ under a square root of $C$ and applying the Cauchy–Schwarz inequality. Classify the interval as strictly positive, strictly negative or containing zero. Equality at either endpoint belongs in the last category. Strictly positive or negative intervals must exclude the origin in two dimensions. The converse need not hold. A strictly negative interval must exclude the applied positive displacement. The control has no target sign.

For example, consider a fitted displacement of 4 m north with $C=I$ in square meters. The squared distance to the origin is 16. Both boundaries, 5.991 and 8.189 to three decimals, exclude the origin. Yet the interval for the east component is centered on zero in both cases.

Treat the imposed axis as an evaluation quantity. The sign of a component and exclusion of zero displacement answer different questions. Neither establishes the accuracy of the magnitude or the cause of the warning. Do not turn the projection onto the known displacement into a live detector.

## Checks and reporting

* For each displaced direction report the raw positive signs, strictly positive intervals, strictly negative intervals and intervals containing zero. Give fractions per scheduled replay and per warned replay. Show the no-warning and missing-fit counts. Report the two-dimensional exclusions of zero and of the imposed shift separately.
* For controls report the proportion of scheduled replays with both a warning and exclusion of zero, and the proportion excluding zero among warnings. A high conditional fraction alone cannot measure unconditional coverage.
* Keep the three rules paired on identical estimates. Show how often changing the boundary or the covariance removes or adds a directional result. A larger boundary at fixed covariance can only widen a projected interval. Compare the nine passage rates and repeat the main contrasts after omitting one passage at a time. Preserve denominators and undefined rates. Do not assign independent-trial error bars to the 5,280 replays.
* Check the Gaussian boundary, singular cases, a missed middle report and an ellipse that excludes the origin while its projection contains zero. Reproduce the original signs and warnings. Verify the translation of the fitted center using the control fit on the same prefix at the same cutoff, even if the control itself warned at another time. With the same covariance the squared distance to truth must also agree.
* Use the existing archives read-only, one view at a time. Export aggregate frequencies and anonymous passage totals only. Reconcile all public margins without the archives. Do not discard unfavorable cases or silently substitute a different cutoff.
