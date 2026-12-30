# Can simulated report uncertainty explain the apparent lateral distances?

**KD-590.** The [paired display study](PROJECTION_DISPLAY_REFERENCE.md) showed that a small median error can coexist with large errors at the time of a warning. Use the original unshifted reports to assess the contribution of the simulated horizontal errors to the signed distance. Keep the primary decision fixed. This is a retrospective error budget, independent of the displaced tests.

1. Reuse the two trackers and four age conditions, reporting Guarded with shared timing first. For each original window preserve the report masks, missing observations, frame indices and original warnings. Compute the distance to the horizontal camera bearing with (a) measured image points, (b) projected origins at those exposures and (c) directions to the origin at the actual position measurement times. Check the first two estimates against the paired display archive. At the third stage verify the residual against the simulated horizontal position errors directly.
2. For $n$ included reports let $\mathbf n_i$ be the horizontal unit normal to the corresponding bearing, using the same orientation for all reports in a window. With horizontal standard deviation $\sigma=3$ m and lag-one correlation $\rho=0.9^5$, compute

$$
s^2=\frac{\sigma^2}{n^2}\sum_{i,j}\rho^{|i-j|}\mathbf n_i^\mathsf T\mathbf n_j .
$$

   Use the original receipt indices with gaps. Repeat with $\rho=0$ on exactly the same data. The sign of the whole window does not affect the absolute value. Count estimates with absolute magnitude above the two-sided standard normal 95% cutoff times $s$. This calculation includes only horizontal report errors. It omits measurement error in the bearing, uncertain time and association. Eligibility may also depend on report noise. A nominal cutoff provides no guarantee after selection.

3. Report the cutoff width, observed exceedances and matched changes on the same supported windows. Keep all usable, original warning and originally quiet groups separate. Compute pooled percentages, equal-passage summaries and ranges on removing one contributing passage. Preserve the 188 large controls in the primary sample. For an explicit sensitivity calculation, withhold the single recording that supplied those large estimates and report the changed denominator. This last analysis is post hoc and does not define a filter.
4. Save matched results privately with provenance. Verify public totals against the paired study and independently check the variance and counts before releasing aggregates only. Do not treat repeated windows as independent flights, interpret the interval as a protection level or infer the cause of an individual discrepancy.
