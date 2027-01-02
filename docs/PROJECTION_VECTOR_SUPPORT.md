# How much support did the intervals give the two lateral signs?

Eight seconds after the first warning, the point estimates gave the correct signs for both 25 m shifts in **3,208 of 3,657 updates**. In **none** of the 3,657 did the two projected intervals lie wholly on their respective sides of zero. The narrowest nominal half width was 27.98 m. Even an unshifted estimate of zero would have needed a half width below 25 m to meet the paired criterion.

[Exploratory plan](PROJECTION_VECTOR_SUPPORT_PLAN.md) · [Counts](metrics/projection_vector_support.csv) · [Half widths](metrics/projection_vector_support_widths.csv) · [Public calculation](../airwatch/projection_vector_support.py) · [Archive analysis](../airwatch/projection_vector_support_study.py)

## How we defined support

We used the [same updates](PROJECTION_VECTOR_FOLLOWUP.md) at the first lateral warning and 4 and 8 s later. We retained the original optical track selected without the reported coordinates. Each copy had its own displacement fit using all valid pairs through the cutoff. The evaluator projected the two nominal 95% ellipses across the aircraft course. The known course and shifts entered only at evaluation.

Let $e$ be the unshifted component to the aircraft's right and $w$ the common half width in meters. Under the fixed design the two intervals are centered on $e+25$ and $e-25$. Both estimates have the correct sign when $|e|<25$. Both intervals exclude zero on the correct side when $|e|+w<25$. Both contain their imposed components when $|e|\leq w$. An endpoint at zero precludes support for that sign.

The [report covariance](PROJECTION_VECTOR_COVARIANCE.md) includes a 3 m standard deviation on each horizontal coordinate and correlation $0.9^5$ per second, preserving gaps. We used the nominal ellipse multiplier for one fixed fit and a wider multiplier allowing for three possible cutoffs. The two calculations use identical observations.

## Point and interval comparisons

Of the updates with both point signs correct, Wide counts those with a half width of at least 25 m. Other counts narrower intervals that still failed the joint sign test. Supported counts updates meeting the joint test. The last two columns express that count relative to all 5,280 replays and to the available updates.

| Delay (s) | Rule | Updates | Both points correct | Wide | Other | Supported | Scheduled (%) | Updated (%) |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 0 | Nominal | 3,839 | 1,269 | 1,269 | 0 | 0 | 0.00 | 0.00 |
| 0 | Wider | 3,839 | 1,269 | 1,269 | 0 | 0 | 0.00 | 0.00 |
| 4 | Nominal | 3,826 | 2,494 | 2,494 | 0 | 0 | 0.00 | 0.00 |
| 4 | Wider | 3,826 | 2,494 | 2,494 | 0 | 0 | 0.00 | 0.00 |
| 8 | Nominal | 3,657 | 3,208 | 3,208 | 0 | 0 | 0.00 | 0.00 |
| 8 | Wider | 3,657 | 3,208 | 3,208 | 0 | 0 | 0.00 | 0.00 |

A single displacement can give an interval wholly on the correct side. At 8 s, 809 rightward and 993 leftward intervals did so. The two sets of replays were disjoint. Both intervals contained zero in 1,855 updates. In 76 the rightward interval lay wholly on the wrong side, while the leftward interval lay wholly on the correct side. Reversing the imposed shift exposed an ambiguity that separate counts of correct signs could conceal.

| Delay (s) | Rule | Right correct | Right spans zero | Right wrong | Left correct | Left spans zero | Left wrong |
|---:|---|---:|---:|---:|---:|---:|---:|
| 0 | Nominal | 110 | 3,630 | 99 | 169 | 3,657 | 13 |
| 0 | Wider | 45 | 3,698 | 96 | 119 | 3,720 | 0 |
| 4 | Nominal | 259 | 3,471 | 96 | 293 | 3,530 | 3 |
| 4 | Wider | 102 | 3,628 | 96 | 219 | 3,607 | 0 |
| 8 | Nominal | 809 | 2,772 | 76 | 993 | 2,664 | 0 |
| 8 | Wider | 452 | 3,129 | 76 | 599 | 3,058 | 0 |

## Did the intervals include the imposed values?

Here Wide counts all updates with half width at least 25 m. Miss counts updates for which the imposed component lay outside the projected interval on each copy. The two miss indicators agree because their center errors agree. Miss with support counts misses with both signs supported. The last four columns restrict the counts to replays in which the unshifted stream had warned by the cutoff.

| Delay (s) | Rule | Wide | Miss | Miss with support | Control warned | Both points correct | Supported | Miss |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 0 | Nominal | 3,839 | 168 | 0 | 250 | 60 | 0 | 101 |
| 0 | Wider | 3,839 | 107 | 0 | 250 | 60 | 0 | 97 |
| 4 | Nominal | 3,826 | 150 | 0 | 407 | 198 | 0 | 103 |
| 4 | Wider | 3,826 | 99 | 0 | 407 | 198 | 0 | 99 |
| 8 | Nominal | 3,657 | 126 | 0 | 566 | 440 | 0 | 94 |
| 8 | Wider | 3,657 | 85 | 0 | 566 | 440 | 0 | 81 |

At 8 s, 94 of the 126 nominal misses occurred among the 566 updates with a control warning. The other 32 occurred among 3,091 updates without one. Widening the interval reduced the total from 126 to 85. The comparison conditions on a warning and omits optical and timing errors. The nominal level of a two-dimensional ellipse gives no prescribed miss fraction for its one-dimensional projection after selection.

## By passage

The final column gives the change in paired interval support per scheduled replay, in percentage points. All nine passage differences were zero. The pooled difference, the mean with equal passage weights and the range omitting each passage were also zero. The comparison reuses 55 recordings with 96 histories each. The 5,280 replays do not constitute independent flights.

| Passage | Scheduled | Initial fits | Supported | Fits at 8 s | Both points correct | Supported at 8 s | Change (points) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 480 | 96 | 0 | 93 | 90 | 0 | +0.00 |
| 2 | 480 | 192 | 0 | 170 | 88 | 0 | +0.00 |
| 3 | 480 | 288 | 0 | 285 | 255 | 0 | +0.00 |
| 4 | 480 | 288 | 0 | 288 | 261 | 0 | +0.00 |
| 5 | 480 | 288 | 0 | 282 | 264 | 0 | +0.00 |
| 6 | 480 | 288 | 0 | 285 | 224 | 0 | +0.00 |
| 7 | 480 | 479 | 0 | 384 | 357 | 0 | +0.00 |
| 8 | 960 | 960 | 0 | 920 | 873 | 0 | +0.00 |
| 9 | 960 | 960 | 0 | 950 | 796 | 0 | +0.00 |

## How narrow were the intervals?

After observing the absence of paired support we calculated the minimum and median half widths as a diagnostic. At 8 s the median nominal half width had fallen to 36.61 m from 143.64 m at the first warning. The sample changed with the availability of updates. These minima describe the observed geometries and time spans. They do not set a minimum detectable displacement.

| Delay (s) | Rule | Minimum (m) | Median (m) |
|---:|---|---:|---:|
| 0 | Nominal | 56.08 | 143.64 |
| 0 | Wider | 65.56 | 167.93 |
| 4 | Nominal | 31.24 | 65.10 |
| 4 | Wider | 36.52 | 76.10 |
| 8 | Nominal | 27.98 | 36.61 |
| 8 | Wider | 32.71 | 42.80 |

## Reproduction and limits

Run `python -B -S -m airwatch.projection_vector_support` to print the tables and `python -B -S -m unittest airwatch.test_projection_vector_support` for the [public tests](../airwatch/test_projection_vector_support.py). The rows group the anonymous passage, delay, control warning through the cutoff and ellipse rule. The columns `point` and `right` count correct signs on both copies and on the rightward copy respectively. The fields `rp`, `rn`, `lp` and `ln` count intervals on the correct and wrong sides for each copy. The two `wide` fields distinguish all wide projections from wide projections with both point signs correct. The fields `both`, `miss` and `miss_both` give joint support, misses and their intersection.

The checks reconcile first-warning projections with the [earlier comparison](PROJECTION_VECTOR_AXES.md) and each update with the previous control and sign frequencies. With NumPy and the four local archives, `python -B -m airwatch.projection_vector_support_study ARCHIVE_ROOT` verifies every released count and width summary. [Constructed examples](../airwatch/test_projection_vector_support_study.py) cover rank loss, empty windows, exact endpoints, missing receipts and changes in later reports.

An independent calculation used a QR factorization for the unshifted component and propagated independent innovations of the autoregressive position errors through the fit. It reproduced 106 groups and all six half-width summaries for 11,322 fits across the three delays. This is a calculation on the same recordings. The experiment neither tests competing aircraft identities nor establishes the cause of an observed discrepancy.
