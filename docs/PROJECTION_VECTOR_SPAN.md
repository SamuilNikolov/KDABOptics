# Does spreading out the same number of pairs improve lateral sign recovery?

The first fit used two to four pairs of reports and images. Keeping that number fixed in each of 3,445 complete simulated encounters, the fit recovered both lateral signs in **32.95%** with the earliest pairs, **40.46%** with the latest pairs and **91.26%** with pairs spread over the encounter. Using all pairs gave **90.13%**. The increase over the first fit therefore did not require a larger pair count. All three alternatives used observations obtained after the warning.

[Exploratory plan](PROJECTION_VECTOR_SPAN_PLAN.md) · [Paired counts](metrics/projection_vector_span.csv) · [Alternative selections](metrics/projection_vector_span_choices.csv) · [Calculation](../airwatch/projection_vector_span.py) · [Archive analysis](../airwatch/projection_vector_span_study.py)

## What was held fixed

We retained the [original reversal comparison](PROJECTION_VECTOR_REVERSAL.md). For each of 55 simulated recordings we replayed 96 report histories, using the same optical track selected without the reported coordinates. We kept the original exposure assigned to each valid report under the shared age correction. Of 5,280 encounters, 3,445 supplied at least two valid pairs in each of three successive four-receipt windows. Another 394 met this requirement in only one or two windows and 1,441 in none.

Each displaced copy first warned at 6 s in the complete sample. We kept the warning decisions fixed and changed only which pairs entered the horizontal displacement fit. The fit used each copy separately. The evaluator projected the estimates onto the direction to the aircraft's right. A success required a positive component after a 25 m shift to the right and a negative one after a separate 25 m shift to the left. Zero failed the corresponding test. A rank-deficient fit would remain in the denominator as unavailable.

Let $k$ count the valid pairs through 6 s and $n$ those through 14 s. Early and Late use the first and last $k$ pairs respectively. Spread keeps the endpoints and chooses the remaining pairs at ranks nearest to $j(n-1)/(k-1)$ for $0<j<k-1$, counting from zero and taking the earlier rank at a tie. All uses all $n$ pairs. A missing receipt changes the available ranks. For example, with all twelve pairs, Spread uses ranks 0, 4, 7 and 11. The time span is the elapsed time between the first and last selected scheduled receipts at 1 Hz. It need not equal the interval between exposures or the time to a decision.

## Same encounters, different pairs

Pairs and span are means. The column labeled Both counts encounters that met the sign criterion. Quiet and Warned refer to the unshifted copy over all three windows. Control status and completeness both use subsequent information.

| Sample | Selection | Encounters | Pairs | Span (s) | Both | Unavailable | Both (%) |
|---|---|---:|---:|---:|---:|---:|---:|
| Complete | Early | 3,445 | 3.42 | 2.67 | 1,135 | 0 | 32.95 |
| Complete | Spread | 3,445 | 3.42 | 10.66 | 3,144 | 0 | 91.26 |
| Complete | Late | 3,445 | 3.42 | 2.90 | 1,394 | 0 | 40.46 |
| Complete | All | 3,445 | 10.15 | 10.66 | 3,105 | 0 | 90.13 |
| Quiet | Early | 2,971 | 3.42 | 2.69 | 982 | 0 | 33.05 |
| Quiet | Spread | 2,971 | 3.42 | 10.67 | 2,732 | 0 | 91.96 |
| Quiet | Late | 2,971 | 3.42 | 2.90 | 1,199 | 0 | 40.36 |
| Quiet | All | 2,971 | 10.16 | 10.67 | 2,680 | 0 | 90.21 |
| Warned | Early | 474 | 3.39 | 2.60 | 153 | 0 | 32.28 |
| Warned | Spread | 474 | 3.39 | 10.60 | 412 | 0 | 86.92 |
| Warned | Late | 474 | 3.39 | 2.90 | 195 | 0 | 41.14 |
| Warned | All | 474 | 10.06 | 10.60 | 425 | 0 | 89.66 |

Gains count successes with the first named selection only. Losses count successes with the second only. The differences in percentage points use unrounded fractions.

| Sample | Difference | Gains | Losses | Points |
|---|---|---:|---:|---:|
| Complete | Spread − Early | 2,085 | 76 | +58.32 |
| Complete | Spread − Late | 1,810 | 60 | +50.80 |
| Complete | All − Spread | 121 | 160 | -1.13 |
| Quiet | Spread − Early | 1,811 | 61 | +58.90 |
| Quiet | Spread − Late | 1,573 | 40 | +51.60 |
| Quiet | All − Spread | 97 | 149 | -1.75 |
| Warned | Spread − Early | 274 | 15 | +54.64 |
| Warned | Spread − Late | 237 | 20 | +45.78 |
| Warned | All − Spread | 24 | 11 | +2.74 |

Spread gained 2,085 successes over Early and lost 76. It also gained 1,810 over Late and lost 60. Thus taking the same number of observations near the end gave a much smaller improvement than retaining both endpoints. These selections differ in viewing angle, the particular optical errors sampled and the dependence among report errors. The comparison cannot separate these effects.

## Sensitivity to passage and pair count

Each row gives counts of encounters, followed by the change from Early to Spread in percentage points. The first three rows group by initial count. The other nine group the same encounters by simulated passage in the [original order](PROJECTION_VECTOR_REVERSAL.md).

| Group | Encounters | Early | Spread | Late | All | Change (points) |
|---|---:|---:|---:|---:|---:|---:|
| k = 2 | 390 | 118 | 356 | 78 | 344 | +61.03 |
| k = 3 | 1,234 | 379 | 1,122 | 479 | 1,126 | +60.21 |
| k = 4 | 1,821 | 638 | 1,666 | 837 | 1,635 | +56.45 |
| 1 | 92 | 30 | 90 | 50 | 89 | +65.22 |
| 2 | 94 | 35 | 83 | 33 | 87 | +51.06 |
| 3 | 267 | 83 | 243 | 130 | 240 | +59.93 |
| 4 | 279 | 65 | 258 | 108 | 258 | +69.18 |
| 5 | 279 | 92 | 264 | 116 | 261 | +61.65 |
| 6 | 279 | 67 | 216 | 79 | 222 | +53.41 |
| 7 | 356 | 129 | 325 | 208 | 333 | +55.06 |
| 8 | 890 | 307 | 850 | 440 | 845 | +61.01 |
| 9 | 909 | 327 | 815 | 230 | 770 | +53.69 |

Spread improved on Early in all nine passages. Giving the passages equal weight yielded a mean increase of 58.91 percentage points. Omitting one passage at a time gave pooled increases from 57.36 to 59.98 points. Repeated histories share images and trajectories. These ranges describe sensitivity to the sample and do not provide confidence limits.

The smaller difference between Spread and All depends on the passage. Spread gave 39 more successes overall, but 45 more on passage 9 alone. Excluding that passage left six fewer successes in 2,536 encounters. These data give little reason to discard intermediate observations as a general rule.

## Sensitivity to the interior ranks

For each replay we tried all $\binom{n-2}{k-2}$ choices retaining both endpoints. When $k=2$ there is only one choice. Of 3,445 encounters, 2,837 met the criterion for every choice, 467 for some and 141 for none. All 71,773 fits per stream were available.

Averaging the fraction of successful choices within each encounter and then across encounters gave **91.01%**. Pooling 65,555 successes over 71,773 choices would give 91.34%. That calculation would assign a weight of 45 to an encounter with four pairs retained out of twelve and a weight of one to any encounter with two retained. We gave each encounter equal weight.

## Verification and interpretation

Run `python -B -S -m airwatch.projection_vector_span` from the repository root to reproduce the tables. The first file groups by anonymous passage row, unshifted warning status and $k$. It gives sums of pair counts and elapsed seconds, successes and unavailable fits per selection, and joint successes for Early/Spread, Late/Spread, Spread/All and Early/All. The second groups the endpoint choices by $k$ and $n$. The [public checks](../airwatch/test_projection_vector_span.py) also compare the first and final counts with the earlier analysis.

With the original archives, `python -B -m airwatch.projection_vector_span_study ARCHIVE_ROOT` refits each stream and compares both files. We separately solved the unshifted equations by QR factorization for 82,108 selections, including Early, Late and All in addition to the endpoint choices. Testing whether the absolute unshifted component was below 25 m reproduced every cell in both files. The [constructed cases](../airwatch/test_projection_vector_span_study.py) include rank loss and missing pairs.

The experiment reused nine development passages. A live observer cannot identify the complete sample at 6 s. Correct signs on two simulated copies establish neither accurate displacement magnitude nor correct association with an aircraft. They do not identify the cause of a disagreement.
