# Which false-warning rate does a 5% target describe?

**With the original common boundary, 57 of the 64 repeat panels met a pooled 5% target. None met it when each passage received equal weight in the mean of the nine warning rates.** Both summaries use the same camera tracks, reports and decisions. Their denominators differ.

[Plan](PROJECTION_COMMON_WEIGHT_PLAN.md) · [252 summary rows](metrics/projection_common_weight.csv) · [Calculation](../airwatch/projection_common_weight.py) · [Replay](../airwatch/projection_common_weight_study.py) · [Tests](../airwatch/test_projection_common_weight.py)

## Three ways to sample a passage

For passage $j$, let $S_j$ be the number of scheduled windows, $U_j$ the number with a usable comparison and $W_j$ the number of unshifted warnings. All passages contributed usable windows. Three sampling conventions give different probabilities of a warning.

| Selection | Rate | Relative weight of passage $j$ |
|---|---|---|
| Draw a usable window uniformly from all recordings | $P=\sum_j W_j/\sum_j U_j$ | $U_j$ |
| Draw a passage uniformly, then a scheduled window within it, and condition on usability | $R=\sum_j(W_j/S_j)/\sum_j(U_j/S_j)$ | $U_j/S_j$ |
| Draw a passage uniformly, then a usable window within it | $M=\frac{1}{9}\sum_j W_j/U_j$ | 1 |

Every recording supplied the same number of scheduled windows. Going from $P$ to $R$ removes the effect of unequal recording counts while retaining the weighting by coverage. Going from $R$ to $M$ removes the weighting by coverage. The decomposition depends on this order. The [original threshold comparison](PROJECTION_THRESHOLDS.md) used $R$ for the response with balanced scheduling.

## Results on unshifted reports

The table gives the mean of the percentages over the [64 panels of target reports](PROJECTION_COMMON_TRANSFER.md) with the shared age correction. All three summaries were calculated separately for each panel before averaging. We kept each rule's cutoffs fixed throughout.

| Rule | Pooled $P$ | Balanced schedule $R$ | Mean passage rate $M$ |
|---|---:|---:|---:|
| Fixed threshold of five | 6.38% | 8.37% | 12.42% |
| Original common boundary | 4.65% | 6.16% | 9.67% |
| Threshold from the other eight passages | 4.82% | 6.44% | 10.11% |

At the original common boundary, the mean change from $P$ to $R$ was 1.51 percentage points. The change from $R$ to $M$ was 3.51 points. The paired difference $M-P$ averaged 5.02 points (sample standard deviation 0.20) and ranged from 4.58 to 5.62. With one passage removed at a time, the difference remained positive, ranging from 2.29 to 6.33 points over all repeats and omissions. No repeat met the 5% target under $R$ either.

On the original reports the fixed threshold of five gave 6.81%, 8.68% and 12.88%, respectively. Those figures describe one panel. It is excluded from all 64-repeat summaries.

## Sensitivity to one recording

We separately withheld the [recording that supplied all 188 large estimates](PROJECTION_DISPLAY_REFERENCE.md) in the original comparison. This post hoc check retained all nine passages and their original cutoffs. The original common boundary lost an average of 189.19 usable windows and 188.53 warnings per repeat. The mean rates fell to 3.01%, 3.96% and 5.26%, respectively. All 64 repeats met the 5% criterion for $P$ and $R$. Only 18 met it for $M$. The mean difference $M-P$ was still 2.25 points.

The recording remains in the primary analysis. Removing a recording after identifying large errors overstates the performance achievable without a corresponding screening procedure. A field study should specify the unit sampled and retain flights with no usable comparison in the coverage analysis. None of these rates measures false alerts per hour.

## Verification and reproduction

~~~powershell
python -B -m unittest airwatch.test_projection_common_weight
python -B -m airwatch.projection_common_weight_study Results/common-transfer.sqlite Results/display-uncertainty.sqlite Results/common-weight.sqlite Results/projection_common_weight.csv --until YYYY-MM-DDTHH:MM:SS+00:00
~~~

The second command requires matching private inputs, fresh output paths and a future UTC cutoff. The local archive retains the full and omitted samples by panel, rule and clock and links to the original decisions. Public rows include both report ages. Changes subtract the full sample from the sample without the recording. Omission minima and maxima are computed within each repeat before summarizing. For rates, the column `passed` counts repeats at or below 5%.

An independent check selected the recording from the earlier paired distance archive and reconstructed all three rates as exact rational numbers from the individual window decisions. It checked 42,900 private values and 1,584 public statistics. Regression tests reconcile the original balanced rates and the repeated pooled and passage rates with the parent studies.
