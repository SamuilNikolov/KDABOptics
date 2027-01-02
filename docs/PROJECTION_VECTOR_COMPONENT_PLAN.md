# Does the uncertainty calculation obscure the lateral sign?

The [original projection](PROJECTION_VECTOR_SUPPORT.md) of each nominal 95% ellipse had a half width above 25 m at the 8 s update. Two choices could matter. A projection protects every direction at once, although the experiment evaluates one axis. Ordinary least squares also gives equal weight to reports with correlated errors. We specify this exploratory check after seeing the original result and before comparing the alternatives. All four calculations use the same observations.

## Population and estimand

Use the [3,657 fresh updates](PROJECTION_VECTOR_FOLLOWUP.md) eight seconds after the first warning on the two displaced copies. The first warning was at 6 s for this set. Require a new pair in the final window, without requiring another warning. Use all valid pairs through 14 s. Keep the 5,280 scheduled replays as a second denominator. Compare updated outcomes within each replay. Retain the flag for an unshifted warning by 14 s. The nine simulated passages share motion with detector development.

Keep the selected optical tracks, timing rule, packet gaps and alert threshold unchanged. Each fit sees the bearings and signed distances from only its own stream. Only after fitting, resolve each vector on the axis fixed by the experiment, positive to the right of the course. Neither fitting method receives the imposed displacement or its axis.

## Two fits and two regions

Let $A$ contain the bearing normals and $K$ denote the [report covariance](PROJECTION_VECTOR_COVARIANCE.md) with 3 m standard deviation on each horizontal coordinate and correlation $0.9^5$ per scheduled second. Indices preserve gaps. With rank two, let $G$ denote either the ordinary or generalized least-squares gain,

$$
G_o=(A^\mathsf{T}A)^{-1}A^\mathsf{T},\qquad
G_g=(A^\mathsf{T}K^{-1}A)^{-1}A^\mathsf{T}K^{-1}.
$$

Check that both gains reproduce a constant shift. The covariance difference for $D=G_o-G_g$ is $DKD^\mathsf{T}$ since $DA=0$ and $KG_g^\mathsf{T}=A(A^\mathsf{T}K^{-1}A)^{-1}$. Thus generalized least squares cannot increase the predicted variance on a fixed axis under this model. A smaller variance need not give a smaller observed error.

For unit direction $u$, let $s^2=u^\mathsf{T}GKG^\mathsf{T}u$. Use half width $w=cs$ under each of two conventions.

* Projecting the nominal 95% ellipse gives $c=\sqrt{-2\ln(0.05)}$. This is the original calculation.
* For the single component on a specified axis use $c=\Phi^{-1}(0.975)$, with $\Phi$ the standard normal distribution function. This protects one component at a fixed design under the centered Gaussian report model. It does not apply to a direction chosen from the fitted vector.

For unshifted component $e$, both signs are correct if $|e|<25$ m. Both intervals exclude zero on their respective sides if $|e|+w<25$ m. A miss of the imposed value occurs if $|e|>w$. These copies share the error. They do not provide two independent estimates of coverage.

## What to report

1. Reproduce the original signs, interval counts and widths by ordinary least squares. For each combination report minimum and median half widths, counts with $w<25$ m and counts with support on both copies per update and per scheduled replay. Check each copy separately against zero. Retain misses, including those with support, and control warnings.
2. Count paired gains and losses of correct signs and of interval support when changing the fit under each convention. Examine the distribution of support over passages, with a range omitting one passage at a time. Interpret the range descriptively.
3. For context only, compute the chance of paired support if a design were fixed before measurement and $e$ were exactly centered Gaussian with standard deviation $s$. In this case $|e|<25-cs$ has probability $\max(0,2\Phi(25/s-c)-1)$. The largest such probability over the observed designs follows from the minimum $s$. Preserve rounding uncertainty in that calculation. No such distribution conditional on a warning is assumed for the observed sample.
4. Verify both fits independently with actual receipt gaps. Check that the component interval nests inside the corresponding projected interval and that the fitted center is unchanged by the interval convention. Release grouped counts and summary widths only.

The triggering event involves the reports and images. Optical, timing and association errors are outside this covariance model. The observed comparison cannot establish field coverage, identify a cause or justify using a direction picked after inspecting the residuals. Retain the original projected ellipse in the paper regardless of outcome.
