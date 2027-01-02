# How often did the pooled warning rate conceal differences between passages?

**In 32 of the 57 repeats that met the pooled 5% limit on unshifted warnings, only three of nine passages met it individually.** Six exceeded the limit in those repeats. Across all 64 repeats, no more than five passages met it together.

[Joint counts](metrics/projection_control_limits.csv) · [Earlier transfer summaries](metrics/projection_common_transfer.csv) · [Weighting conventions](PROJECTION_COMMON_WEIGHT.md) · [Displacement grid](PROJECTION_COMMON_THRESHOLD.md)

This is an exploratory comparison of existing simulated reports. The [5% limit](PROJECTION_THRESHOLDS_PLAN.md) was chosen after the original replay. Each repeat replaces target report errors, losses and jitter while retaining the same nine development passages, 55 recordings and reference clock estimates. All counts below use Guarded with shared timing. The original reports used for calibration are excluded from the 64 repeats.

## Comparing the same controls

For each repeat, first pool all usable windows from unshifted reports. The repeat meets the limit if the warning count multiplied by 20 does not exceed the number of usable windows. Apply the same inequality separately to each passage, including all its recordings. Every passage supplied usable windows.

Each row below partitions 64 repeats. The first three columns after the rule count repeats that met the pooled limit. The last three count those that exceeded it. The numbers in the headings refer to how many of the nine passages met the limit individually.

| Rule | Met, 3 | Met, 4 | Met, 5 | Exceeded, 3 | Exceeded, 4 | Exceeded, 5 |
|---|---:|---:|---:|---:|---:|---:|
| Fixed at five | 0 | 0 | 0 | 64 | 0 | 0 |
| Common boundary | 32 | 20 | 5 | 5 | 2 | 0 |
| Other eight passages | 29 | 16 | 3 | 15 | 1 | 0 |

The fixed rule warns at or above five. The common rule warns strictly above the 556th largest original control score. The last rule recomputes the boundary for each target passage after excluding its recordings from the original calibration. We kept each rule fixed across repeats. Omitting a passage from threshold calibration does not remove its motion from detector development.

At the common boundary, 52 of 57 pooled successes had fewer than five passing passages. With calibration on the other eight passages, the corresponding count was 45 of 48. Passages with more usable windows carry more weight in the pooled rate. The table gives no passage identities or evidence that the same passages always passed.

The [earlier summaries](PROJECTION_COMMON_TRANSFER.md) give the two margins. With the common boundary, 57 repeats passed overall and 37 had exactly three passages meeting the limit. The latter count follows from the reported range, mean and sample standard deviation. For counts supported on 3, 4 and 5, subtracting three gives values 0, 1 and 2 with sum 32 and sum of squares 42. Hence five repeats had five passing passages, 22 had four and 37 had three. The two margins alone place the overlap between 57 + 37 − 64 = 30 and 37. The archived joint tally gives 32.

## Implications for a detection limit

On the original unshifted controls the common rule allowed 555 warnings among 11,102 usable windows. Lowering the threshold to include the next tied score would violate the 5% limit. This gives an upper bound on the number of **raw** warnings from any single threshold on this score for these controls. The number of new warnings can change in either direction when the set of quiet controls changes. With 25 m forward, 555 + 678 new − 37 cleared = 1,196 raw warnings.

The illustrative criteria additionally required two-thirds coverage (10,560 of 15,840 scheduled windows) and warnings on 90% of usable windows. The [signed grid](metrics/projection_common_threshold.csv) gave the following results at the common boundary on the original reports.

* Neither direction along the course met the response criterion at any tested level.
* Both lateral directions met all three criteria at 20, 25 and 40 m. All three magnitudes in both directions retained every usable control with the same reports. Each met the response criterion on all nine single-passage omissions. The same seven omissions met coverage because membership was unchanged.
* At 60 m only the rightward shift retained enough comparisons (10,742 rightward, 10,450 leftward). At 100 m coverage failed on both sides (7,894 and 6,425).

No tested magnitude qualified at that and every larger tested level through 100 m. Thus 20 m cannot be interpreted as a minimum reliably detectable displacement. The 64 repeats considered only the unshifted, 25 m forward and 25 m rightward cases. Under each of the three rules the rightward response and coverage criteria held in every repeat. The forward response criterion held in none.

## Verification

Run `python -B -S -m airwatch.projection_control_limits` and `python -B -S -m unittest airwatch.test_projection_control_limits` from the repository root. The [public check](../airwatch/projection_control_limits.py) reconstructs all 32 signed level decisions and the requirement through 100 m, then checks the joint tally against [transfer](metrics/projection_common_transfer.csv) and [weighting](metrics/projection_common_weight.csv) summaries. The checks cannot recover the pairing from marginal rates alone.

With the matching private transfer archive and its provenance file, run `python -B -S -m airwatch.projection_control_limits_study ARCHIVE.sqlite PROOF.local.json` to print the aggregate CSV. The [reader](../airwatch/projection_control_limits_study.py) verifies the archive and source CSV hashes and checks the archived counts against the recorded decisions. A separate calculation regrouped the three-state decisions for 9,266,400 scheduled comparisons at shared timing, including the original calibration history, and matched all 11 nonzero cells after excluding that history. Recomputing both timing conditions from the archived counts reproduced all 570 rows of the earlier transfer summary.
