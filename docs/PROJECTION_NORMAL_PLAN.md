# Can we report a displacement in meters at the first warning?

The [comparison of axes](PROJECTION_VECTOR_AXES.md) found different signs when the same horizontal estimate was projected onto the bearing normal and the imposed shift. Here the observer must return a signed distance without knowing the shift, aircraft course or unshifted control. The question concerns the component perpendicular to the observed horizontal bearing. The component along the bearing remains unknown. This is an exploratory follow-up on the same nine simulated development passages.

## Define the measurement before scoring

Keep the original Guarded image selection, shared timing correction, report masks, losses and threshold of five. Compare the unshifted reports and separate copies shifted 25 m forward, right or left. Each stream stops at its own first warning at 6, 10 or 14 s. Keep all valid pairs through that decision, including earlier isolated pairs. Do not select by future coverage, agreement with the control, identity inferred from reports or the other shifts.

Use east and north coordinates. Write $\mathbf b_i$ for the unit horizontal ray obtained from the image. Let $\mathbf B=\sum_i\mathbf b_i$ and $J(x,y)=(-y,x)$. The scoring axis is the fixed counterclockwise rotation $\mathbf n=J\mathbf B/\|\mathbf B\|$. The same convention applies to all streams, including controls. On a near-radial approach this normal points approximately toward the aircraft's right. It need not do so on departure. Define $z_i$ by equation (5) of the [paper](../paper/manuscript.pdf#page=3). The primary estimate is

$$
\hat q=-\frac{\sum_i z_i}{\|\mathbf B\|}.
$$

Report it in meters. The denominator is the length of the vector sum of unit bearings, which is at most the number of included pairs. A zero sum leaves the direction undefined. Record the smallest observed ratio of this length to the pair count. This is a diagnostic for cancellation, with no exclusion rule chosen from the observed errors. As a comparator, project the original ordinary least squares estimate onto the same normal using the same observations. Record rank loss separately. The scalar estimate remains defined for coincident nonopposing bearings.

## Check the estimand

For a fixed set of pairs and a constant horizontal shift $\mathbf h$, linearity of the bearing distance gives

$$
-\sum_i \Delta z_i = (J\mathbf B)^\mathsf{T}\mathbf h,\qquad
\Delta\hat q = \mathbf n^\mathsf{T}\mathbf h.
$$

The evaluator uses $q=\mathbf n^\mathsf{T}\mathbf h$ as the target after computing the estimates. The sign of $\mathbf h$ never selects an axis or enters the measurement. Check the identity against the original unshifted reports at each displaced cutoff, whether or not the control warned. Also verify the corresponding translation for each available rank-two fit. Equal errors at equal cutoffs do not imply equal errors across populations selected at their own warnings. A constant shift parallel to the mean bearing can give $q=0$ regardless of its length. Neither estimate supplies an independent aircraft range or a full horizontal position.

## Report errors and support

For each stream retain scheduled replays, replays without a usable window, usable replays without a warning, the three warning times, missing estimates and available comparisons. Preserve all first warnings regardless of control outcome. Reconcile them with the [existing decision counts](metrics/projection_vector_schedule.csv) and [lateral results](metrics/projection_vector_axes.csv). Retain separate totals for the nine passages in their existing anonymous order.

For each estimator tabulate signed errors $\hat q-q$ in meters. Count absolute errors at most 5 m, above 5 through 10 m, above 10 through 25 m and above 25 m. Keep negative, zero and positive errors separate. These descriptive cutoffs correspond to one fifth, two fifths and the full imposed length. They define no operational tolerance. Publish paired frequencies so that gains and losses at 5 m can be recovered. Divide the count of warnings within 5 m by both warnings and scheduled replays. Withhold a rate when its denominator is zero. Report the range of the first fraction after omitting one passage at a time.

Report the signed median error, median and 90th percentile absolute error and the median absolute target from the unrounded observations. Use linear interpolation between adjacent order statistics at zero-based index $(n-1)p$. Keep the measured target distinct from 25 m, especially in the forward condition. A small error in the normal component cannot establish the size of a forward displacement.

## Verification and release

Test translations to either side, a parallel shift, coincident and opposed bearings, missing and later observations, changes of coordinate frame and errors on bin boundaries. Independently reconstruct the counts, target projections and quantiles from the frozen simulation archives. Publish aggregate frequencies and summaries only. Public checks should verify the denominators, paired changes and consistency of quantiles with the bins. Exact quantiles require the local observations. No additional recordings, new trajectories or field measurements enter this comparison.
