# Distance across the camera bearing at the first warning

For a 25 m lateral displacement the estimated component across the bearing was within 5 m of its target at **3,574 of 3,839 first warnings (93.10%)**. Counting all 5,280 scheduled replays gives **67.69%**. The error exceeded 5 m at 265 warnings and 1,441 replays lacked a usable window. The two directions reused the same observations.

[Analysis plan](PROJECTION_NORMAL_PLAN.md) · [Paired counts](metrics/projection_normal.csv) · [Quantiles](metrics/projection_normal_summary.csv) · [Public calculation](../airwatch/projection_normal.py) · [Archive calculation](../airwatch/projection_normal_study.py)

This page scores the imposed component. The [paired reference analysis](PROJECTION_NORMAL_REFERENCE.md) also scores the same measurements against the transverse discrepancy of the full noisy report at its represented epoch.

## What is the target?

Each replay combined one of 55 recordings of nine simulated development passages with one of 96 report histories. Guarded selected the track from the imagery alone. We retained the original timing correction, loss pattern and warning threshold. Each stream stopped at its own first warning, even if the corresponding unshifted reports had also triggered a warning. We included isolated pairs from earlier windows. A replay could contribute without three usable windows.

Let $\mathbf b_i$ be the observed horizontal unit bearing in east and north coordinates, $\mathbf B=\sum_i\mathbf b_i$, and $\mathbf n=(-B_N,B_E)/\|\mathbf B\|$. We used the same rotation for every stream. With $z_i$ the [signed distance](PROJECTION_BEARING.md) before reversal on approach, the scalar estimate and its evaluation target were

$$
\hat q=-\frac{\sum_i z_i}{\|\mathbf B\|},
\qquad q=\mathbf n^\mathsf{T}\mathbf h.
$$

The estimator uses the image bearings and reported positions relative to the camera. Only the evaluator sees the constant imposed horizontal shift $\mathbf h$. The signed error is $\hat q-q$. For a fixed set of pairs, adding $\mathbf h$ increases the estimate by exactly $q$. The error is therefore the unshifted estimate at that same cutoff. This identity does not require the control to have warned. A shift parallel to $\mathbf B$ has zero target regardless of its length.

## Results in meters

Each row uses that stream's first warnings. The target column gives the median absolute projection of the imposed shift. The last three columns summarize scalar errors. P90 denotes the 90th percentile of the absolute error.

| Shift | Warnings | Target | Median signed | Median absolute | P90 |
|---|---:|---:|---:|---:|---:|
| None | 602 | 0.00 | 0.77 | 1.82 | 75.65 |
| Forward | 1,098 | 3.79 | 0.89 | 1.57 | 6.61 |
| Right | 3,839 | 24.84 | −0.08 | 1.76 | 4.41 |
| Left | 3,839 | 24.84 | −0.08 | 1.76 | 4.41 |

The 25 m forward shift projected to a median absolute target of only 3.79 m. A zero estimate would already fall within 5 m for at least half the forward warnings. The small median absolute error measures agreement on one component. It does not show that the full forward displacement can be recovered.

There were 96 positive errors above 25 m in each stream, all on the same passage. These account for 15.95% of control warnings and 2.50% of rightward warnings. This difference in fractions helps explain why the control P90 was so much larger. The counts share imagery across histories and streams. They cannot establish a prevalence in new flights.

## Coverage and comparison with the fitted vector

Each stream contained 5,280 scheduled replays, including 1,441 without a usable window. Quiet denotes at least one usable window without any warning in the replay. The last column gives the range of the percentage within 5 m among warnings after omitting one passage at a time.

| Shift | Quiet | Within 5 m | Per warning (%) | Per scheduled replay (%) | Omission range (%) |
|---|---:|---:|---:|---:|---:|
| None | 3,237 | 483 | 80.23 | 9.15 | 76.56–95.43 |
| Forward | 2,741 | 966 | 87.98 | 18.30 | 85.93–96.40 |
| Right | 0 | 3,574 | 93.10 | 67.69 | 91.84–95.39 |
| Left | 0 | 3,574 | 93.10 | 67.69 | 91.84–95.39 |

In controls the within-5 m count describes small transverse estimates at unshifted warnings. Every such warning is a false alarm in this simulation. The 5 m threshold is descriptive. These results condition on the original warning and give no accuracy guarantee outside these recordings.

The smallest ratio of $\|\mathbf B\|$ to the pair count was 0.999755. All first warnings admitted both estimates. Projecting the [least squares fit](PROJECTION_VECTOR_AXES.md) onto the same normal changed no signed error bin and gave no gain or loss at 5 m. The two estimates can differ numerically. A scalar estimate still exists for identical bearings where the two-dimensional fit loses rank.

Both lateral shifts first warned at 6 s in 3,768 replays and at 10 s in 71. Within each replay they used identical pairs through the same cutoff. Their targets had opposite signs and their errors agreed to numerical precision. They are paired evaluations of the same imagery.

## Would reporting zero also meet the criterion?

We added this comparison after observing that the median projected forward shift fell below 5 m. We retained the original warning times, pairs and scalar estimates. Reporting zero on each warning has absolute error $|q|$. We compared this with $|\hat q-q|$ before rounding. This exercise changes only the reported distance. It cannot change which windows trigger a warning.

The middle four columns partition the warnings according to which estimates fell within 5 m. The final two compare absolute errors directly, including when both estimates met the criterion or both missed it. No errors tied.

| Shift | Both | Scalar only | Zero only | Neither | Scalar closer | Zero closer |
|---|---:|---:|---:|---:|---:|---:|
| None | 483 | 0 | 119 | 0 | 0 | 602 |
| Forward | 966 | 0 | 132 | 0 | 867 | 231 |
| Right | 0 | 3,574 | 0 | 265 | 3,743 | 96 |
| Left | 0 | 3,574 | 0 | 265 | 3,743 | 96 |

**Reporting zero was within 5 m at all 1,098 forward warnings.** Every 25 m forward displacement in this selected sample projected to 5 m or less across the mean camera bearing. The measured component was closer in 867 of 1,098 cases (78.96%), but missed the tolerance in 132. The 5 m criterion alone cannot show whether the camera supplied useful information about forward motion.

For either lateral shift, reporting zero never met the criterion. The scalar estimate was closer in 3,743 of 3,839 warnings (97.50%) and met the criterion more often on each of the nine passages. The same image and report histories appear under both shifts. In controls zero is the evaluation target by construction.

[Paired frequencies](metrics/projection_normal_zero.csv) · [Calculation](../airwatch/projection_normal_zero.py) · [Archive comparison](../airwatch/projection_normal_zero_study.py)

The scalar column records the original signed error bin. Zero gives the bin of the absolute target. Closer identifies the smaller absolute error. The [public checks](../airwatch/test_projection_normal_zero.py) reconcile each passage with the earlier signed counts. A separate position-based calculation compared squared errors using the sign of $\hat q(\hat q-2q)$ and reproduced all 130 frequencies.

~~~text
python -B -S -m airwatch.projection_normal_zero
python -B -S -m unittest airwatch.test_projection_normal_zero
python -B -m airwatch.projection_normal_zero_study PATH_TO_ARCHIVES
~~~

## Verification

~~~text
python -B -S -m airwatch.projection_normal
python -B -S -m unittest airwatch.test_projection_normal
~~~

The row numbers follow the [anonymous passage totals](metrics/projection_vector_ellipse_groups.csv). First gives the warning time in seconds, quiet or unusable. Each estimator column uses signed bin numbers. Magnitudes 1, 2, 3 and 4 indicate absolute errors in (0, 5], (5, 10], (10, 25] and above 25 m. Zero denotes exact agreement, a dash no warning and U an unavailable estimate. Encounters gives the frequency. Public checks reconstruct the schedules, paired changes and omission ranges and bound the reported quantiles using both adjacent ranks.

Exact quantiles require the five local archives and NumPy. We interpolated at zero-based rank $(n-1)p$ before rounding. The calculation checks all report masks and verifies the translation identity for both estimates at each displaced cutoff.

~~~text
python -B -m unittest airwatch.test_projection_normal_study
python -B -m airwatch.projection_normal_study PATH_TO_ARCHIVES
~~~

A separate calculation reconstructed signed distances from the reported positions, camera location and bearing angles. It orthogonalized the two fit columns in a frame aligned with the mean bearing. It reproduced all 252 aggregate frequencies and all 40 numerical summary values within $10^{-8}$ in their respective units.
