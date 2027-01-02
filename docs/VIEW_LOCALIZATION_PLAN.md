# Can image error account for the difference between viewpoints?

The [analytical comparison](VIEW_GEOMETRY.md) used the exact projected origin of the aircraft in both views. With the nominal age correction, the 25 m forward shift produced 2,214 new warnings obliquely and 163 near the flight axis. These counts are already known. We ask how far the comparison could move under bounded errors in locating that point.

This is an exploratory calculation with the public geometry of [ten further paths](VIEW_PANEL_PLAN.md). It neither measures localization accuracy nor supplies the [pending camera recordings](VIEW_PANEL_STATUS.md). The nine passages used in detector development have a separate [alignment analysis](PROJECTION_ALIGNMENT.md).

## Fixed comparisons

Use the original two camera poses, 96 histories of 1 Hz reports per path and three nonoverlapping four-receipt windows per history. Keep losses, errors, jitter, trajectory, exposure times and report membership fixed. Compare the unshifted stream with the 25 m forward shift. Retain the 500 ms correction under nominal timing and with an additional 100 ms of hidden age. Evaluate the two timing conditions separately.

At one site, let $x$ and $y$ be the two mean image residual vectors in a supported window, for original and displaced reports respectively. Residuals are measured in pixels and multiplied by $1000/f$. One unit is about 4.414 pixels at the specified 16.5 degree horizontal field and 1,280 pixel width. Use the existing threshold $T=5$.

Add a common vector $u$ to the two residuals, with $\|u\|\leq B$. The same image observation contributes in both conditions. This disk also bounds the mean when each contributing image error is in the disk. Every mean in the disk is attainable within one window by assigning the same error to its observations. We hold assignment and support fixed. An incorrect identity, missed track or change of included reports falls outside this comparison.

Use $B$ of 0, 0.25, 0.5, 1, 1.5, 2, 2.5 and 3 scaled units. The 1 unit allowance has the same scale as the [landmark check](ROOFTOP_VALIDATION.md). Passing a landmark check does not imply a bound at the aircraft. We assign no distribution to these errors.

## Guaranteed and possible new warnings

A new warning requires **both** $\|x+u\|<T$ and $\|y+u\|\geq T$. The strict inequality on the control matters.

* The new warning occurs for every allowed error exactly when $\|x\|+B<T$ and $\|y\|-B\geq T$.
* It can occur only if $\|x\|-B<T$ and $\|y\|+B\geq T$. These two tests alone can allow incompatible choices of $u$. For example, take $x=y=(5,0)$ and $B=1$. Both tests pass but the two decisions always agree.

For the exact possibility test, first require the two necessary inequalities. If $x=y$, a new warning is impossible. Otherwise the farthest shifted residual on the full error disk is attained at $u=B y/\|y\|$. Here $\|y\|>0$ because $B<T$. Accept if the control is strictly quiet there.

If this point fails, put $z=x+u$ and $d=y-x$. The maximum of $\|z+d\|$ on the intersection of the closed disks $\|z\|\leq T$ and $\|z-x\|\leq B$ must then occur on the circle $\|z\|=T$. An interior maximum away from that circle would also be a local maximum on the full error disk, whose only local maximum is the farthest point just tested. There exists a strictly quiet feasible point by the first necessary inequality. Hence a boundary maximum strictly above $T$ permits a small move toward that quiet point while retaining a warning. Equality alone on this excluded boundary is insufficient.

On the circle, write $h=T^2+\|x\|^2-B^2$. The allowed arc satisfies $2x^\mathsf{T} z\geq h$. The shifted score exceeds the threshold if $\|d\|^2+2z^\mathsf{T}d>0$. Maximize the dot product on this arc. If $Td/\|d\|$ is allowed, it supplies the maximum. Otherwise the two endpoints are

$$
z_\pm=\frac{h x \pm \sqrt{4T^2\|x\|^2-h^2}\,(-x_2,x_1)}{2\|x\|^2}.
$$

The [calculation](../airwatch/view_localization.py) rescales each finite input to integers using its exact parsed ratio. It compares terms of the form $a+b\sqrt c$ by sign before squaring. This preserves threshold equality for the supplied numbers. It does not remove error in generating the camera projections.

## Counts and interpretation

1. Reconcile all zero-radius decisions with the published [per-view totals](metrics/view_geometry.csv) and [paired differences](metrics/view_geometry_contrast.csv). Retain 2,880 scheduled windows per site and timing condition. The 37 unavailable windows contribute no warning. Do not select only the controls quiet at zero error.
2. Count guaranteed and possible control warnings separately. Count guaranteed and possible new warnings per site. Record how often treating the control and shifted perturbations as independent choices would overstate what is possible. Check that the guaranteed sets shrink and the possible sets grow with radius.
3. For the difference in new warnings, oblique minus near, subtract the near upper count from the oblique lower count for a lower limit and conversely for the upper limit. Divide by the scheduled count. A positive lower limit establishes the ordering throughout this error model. A lower limit at or below zero gives no such assurance.
4. Report how many paths retain a strictly positive lower limit. At one unit give the range of the scheduled lower limit on withholding a path or aircraft type in turn. The two paths per type are paired in the original design. These ranges describe sensitivity to the paths chosen.
5. The per-window limits allow the error to vary between sites and windows. Repeated histories reuse exposures. Summing individual extrema gives outer bounds even if no joint set of image errors achieves the sums. The limits are neither confidence intervals nor predictions of detector performance.
6. Verify all cells by a second calculation that minimizes the control score over the region where the shifted score reaches the threshold. Compare the exact and angular tests on nondegenerate cases. Check tangencies, zero radius, scale and rotation separately. Release aggregate counts only.

The [tests](../airwatch/test_view_localization.py) include 5,000 constructed pairs and a case where moving an error bound by $10^{-55}$ changes feasibility.

    python -B -S -m unittest airwatch.test_view_localization
