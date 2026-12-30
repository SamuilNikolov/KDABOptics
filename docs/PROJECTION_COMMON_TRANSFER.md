# Do the control limits hold on different simulated reports?

**A single boundary fixed on the original reports kept unshifted warnings at or below 5% in 57 of the 64 repeat panels. No panel met this criterion on all nine passages.** Estimating the boundary for each passage from the other eight reduced the number of qualifying panels to 48.

[Plan](PROJECTION_COMMON_TRANSFER_PLAN.md) · [570 summary rows](metrics/projection_common_transfer.csv) · [Calculation](../airwatch/projection_common_transfer.py) · [Replay](../airwatch/projection_common_transfer_study.py) · [Tests](../airwatch/test_projection_common_transfer.py)

## What was held out?

We applied three rules to each [repeat panel](PROJECTION_REPEATS.md). The first was the primary threshold of five. The second used the [common boundary](PROJECTION_COMMON_THRESHOLD.md) from all original Guarded controls with the shared age correction. The third excluded the target passage and all its recordings from the original calibration. The last two rules warned for scores strictly above the excluded boundary. Thresholds were fixed before scoring the repeats and were unchanged under the additional 100 ms delay.

The 64 repeats used different errors, losses and jitter from the original panel. Each reused the same camera recordings and reference age estimates. No target passage contributed to its own cutoff under the third rule. All nine passages had been used during detector development.

## Shared age correction

Each entry in the three response columns is the mean of 64 percentages among usable windows. Displaced percentages count raw warnings. Each panel contained 15,840 scheduled windows. The mean coverage was 70.49%.

| Norm rule | Unshifted (%) | 25 m forward (%) | 25 m right (%) | Panels with at most 5% unshifted warnings |
|---|---:|---:|---:|---:|
| Fixed at five | 6.38 | 14.78 | 100.00 | 0 / 64 |
| Original common boundary | 4.65 | 11.04 | 99.99 | 57 / 64 |
| Other eight passages | 4.82 | 11.45 | 99.84 | 48 / 64 |

For all three rules and every repeat, both shifts retained at least two thirds of the scheduled windows. The 25 m rightward shift met the 90% response criterion throughout. The forward shift never did. Consequently, the last column also gives the number of panels meeting all three criteria at 25 m rightward. None met them forward.

At the original common boundary, the unshifted rate ranged from 3.86% to 5.37% (sample standard deviation 0.30 percentage points). Using the other eight passages raised the pooled unshifted rate by 0.18 points on average. One panel newly met the control criterion and ten ceased to meet it. The average number of new forward warnings was 744.34 at the original boundary, 773.11 with the other passages and 990.69 at five. Each new warning required a quiet control with matching report membership under that rule.

## Passage differences

At the original common boundary, only three to five of the nine passages met the 5% control criterion individually in any given repeat. Computing the unshifted percentage separately for each passage and averaging the nine percentages gave a repeat mean of 9.67%, compared with 4.65% when pooling all usable windows. The corresponding passage mean under the other-passage rule was 10.11%.

These calculations weight the denominators differently. An arithmetic mean of passage percentages gives equal weight to each passage with usable observations. The [earlier threshold study](PROJECTION_THRESHOLDS.md) instead averaged the warning yield and coverage per scheduled window separately before dividing. That ratio still weights passages by coverage.

## Extra report age

With an additional 100 ms of age the original common boundary met the pooled control criterion in 55 repeats. One panel gained and three lost that status. The average forward response dropped from 11.04% to 9.32%. The mean reduction in new forward warnings was 173.69 per panel, with individual reductions of 117 to 217.

## Reproduction and verification

~~~powershell
python -B -m unittest airwatch.test_projection_common_transfer
python -B -m airwatch.projection_common_transfer_study Results/projection-repeats.sqlite Results/projection-common-threshold.sqlite Results/report-projection.sqlite Results/pixel-clock.sqlite Results/vectors.sqlite Results/common-transfer.sqlite Results/projection_common_transfer.csv --until YYYY-MM-DDTHH:MM:SS+00:00
~~~

The second command requires matching private inputs, fresh output paths and a future UTC cutoff. The local archive retains cutoffs, three-state decisions and counts linked to recorded exposures, masks, calibration membership and repeat seeds. Summary rows distinguish the original panel from the 64 repeat statistics. The columns `passed`, `added` and `removed` count panels satisfying a criterion or changing status on a paired comparison. Rate differences are percentage points. The `equal_new_pct` denominator is the number scheduled within each passage.

A separate calculation regenerated the target reports, matched exposures, projected camera coordinates directly and reconstructed 18,532,800 decisions including missing outcomes, the original reports and both ages. One original score was at the excluded boundary. The exact archived residual resolved that comparison. The check reproduced all 3,636 summary statistics and criterion counts. Public regression tests also compare fixed-threshold outcomes with the earlier repeat study. These results characterize simulated reports on the available camera tracks. They cannot establish field false-warning rates.
