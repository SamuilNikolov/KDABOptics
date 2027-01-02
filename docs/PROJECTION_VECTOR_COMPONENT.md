# Would a single specified component resolve the lateral sign?

At the 8 s update, projecting the joint ellipse gave **no paired support** for opposite 25 m shifts under either fit. With nominal 95% intervals for the lateral component alone, **49 of 3,657** updates met the same sign criterion under ordinary least squares and **110 of 3,657** under generalized least squares. All 110 came from three of the nine simulated passages. Narrowing the intervals also increased the number of times the imposed shift fell outside them.

[Exploratory plan](PROJECTION_VECTOR_COMPONENT_PLAN.md) · [Counts](metrics/projection_vector_component.csv) · [Widths](metrics/projection_vector_component_widths.csv) · [Public calculation](../airwatch/projection_vector_component.py) · [Archive analysis](../airwatch/projection_vector_component_study.py)

## What changes with the interval?

The [original comparison](PROJECTION_VECTOR_SUPPORT.md) projected the nominal 95% ellipse onto the axis across the course. Its half width is 2.448 times the component standard deviation $s$. Under the centered Gaussian report model at a fixed design, this projection includes the true value of a specified component with probability 98.56%. A nominal 95% interval for just that component has half width $1.960s$. The latter applies to an axis specified independently of the estimate. The evaluation uses the known course. The fit receives neither the axis nor the imposed shift.

For a common unshifted error $e$ and half width $w$, both point estimates give the correct sign when $|e|<25$ m. Both intervals lie wholly on their respective sides of zero when $|e|+w<25$ m. The second requirement is stringent even for a fitted component with the right sign. For example, at $w=23$ m the magnitude of the error must be below 2 m. The two shifts are controlled copies of the same observations. A receiver would observe only one stream.

We retained [all 3,657 updates](PROJECTION_VECTOR_FOLLOWUP.md) eight seconds after the first warning, out of 5,280 scheduled replays. Optical selection, report times, warnings and usable pairs were identical in the four comparisons. The generalized fit accounts for the [simulated covariance](PROJECTION_VECTOR_COVARIANCE.md) when weighting the observations. Both methods propagate the same covariance with time gaps preserved.

## Half widths and paired signs

Minimum and median refer to half widths in meters. Narrow counts updates where $w<25$ m. Points counts correct signs on both copies. Supported counts updates where both intervals lie wholly on the correct side. The two observed rates use the update and schedule denominators respectively. The last column is a separate calculation for the most favorable design.

| Fit | Region | Minimum | Median | Narrow | Points | Supported | Updates (%) | Schedule (%) | Model peak (%) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Ordinary | Ellipse | 27.981 | 36.606 | 0 | 3,208 | 0 | 0.00 | 0.00 | 0 |
| Ordinary | Component | 22.405 | 29.311 | 814 | 3,208 | 49 | 1.34 | 0.93 | 17.95–17.97 |
| Generalized | Ellipse | 27.016 | 34.881 | 0 | 3,254 | 0 | 0.00 | 0.00 | 0 |
| Generalized | Component | 21.632 | 27.930 | 1,057 | 3,254 | 110 | 3.01 | 2.08 | 23.97–23.98 |

For the last column only, suppose that the observation times and bearings were fixed in advance and $e$ were exactly centered Gaussian with standard deviation $s$. With $w=cs$, the probability of paired support would be $\max(0,2\Phi(25/s-c)-1)$. We evaluated it at the smallest $s$ for each fit. The range allows for rounding the minimum half width to the nearest millimeter, with the displayed limits rounded outward. It describes the best geometry in this sample under those assumptions. It is neither an observed success rate nor a confidence interval. Selection by a warning, timing errors, optical bias and mistaken association are outside that calculation.

## What was lost when the interval narrowed?

For each shift, Correct and Wrong count intervals wholly on the indicated side of zero. The remainder include zero. A miss means the interval excluded the imposed value. Both copies miss together because the errors are identical. Overlap counts misses that nevertheless supported both signs. The last three columns restrict the counts to the 566 updates with an unshifted warning by 14 s.

| Fit | Region | Right correct | Right wrong | Left correct | Left wrong | Miss | Overlap | Control points | Control supported | Control miss |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Ordinary | Ellipse | 809 | 76 | 993 | 0 | 126 | 0 | 440 | 0 | 94 |
| Ordinary | Component | 1,409 | 76 | 1,493 | 0 | 257 | 0 | 440 | 4 | 111 |
| Generalized | Ellipse | 896 | 76 | 1,167 | 0 | 126 | 0 | 434 | 0 | 88 |
| Generalized | Component | 1,446 | 76 | 1,688 | 0 | 266 | 0 | 434 | 7 | 112 |

Under generalized least squares the component interval missed the imposed value in 266 updates (7.27%). There were 112 misses among 566 updates with a control warning and 154 among the remaining 3,091 updates. These strata depend on the same reports used in the fit. A live receiver would lack the paired control.

## What changed when we weighted the reports?

Gains and losses are paired within replay, moving from ordinary to generalized least squares. The point estimate depends on the fit alone. Its two signs were correct in 87.72% of updates under ordinary least squares and 88.98% under generalized least squares. For component intervals the net gain of 61 supported pairs comprised 76 gains and 15 losses.

| Region | Point gains | Point losses | Support gains | Support losses |
|---|---:|---:|---:|---:|
| Ellipse | 108 | 62 | 0 | 0 |
| Component | 108 | 62 | 76 | 15 |

Only passages 1, 7 and 8 contributed any paired interval support. Omitting one passage at a time gave 0.40% to 1.81% support among updates for the ordinary component interval and 1.47% to 4.06% for the generalized component interval. All passages shared motion with detector development and many histories shared images. These ranges describe sensitivity to the passage mix.

| Passage | Scheduled | Updates | Ordinary ellipse | Ordinary component | Generalized ellipse | Generalized component |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 480 | 93 | 0 | 9 | 0 | 14 |
| 2 | 480 | 170 | 0 | 0 | 0 | 0 |
| 3 | 480 | 285 | 0 | 0 | 0 | 0 |
| 4 | 480 | 288 | 0 | 0 | 0 | 0 |
| 5 | 480 | 282 | 0 | 0 | 0 | 0 |
| 6 | 480 | 285 | 0 | 0 | 0 | 0 |
| 7 | 480 | 384 | 0 | 36 | 0 | 62 |
| 8 | 960 | 920 | 0 | 4 | 0 | 34 |
| 9 | 960 | 950 | 0 | 0 | 0 | 0 |

## Reproduction

Run `python -B -S -m airwatch.projection_vector_component` for the tables and `python -B -S -m unittest airwatch.test_projection_vector_component` for the [checks](../airwatch/test_projection_vector_component.py). The [counts](metrics/projection_vector_component.csv) use the [original field definitions](PROJECTION_VECTOR_SUPPORT.md#reproduction-and-limits) with a row for each passage, control warning status, fit and region. The two added fields `same_point` and `same_both` count successes common to both fits under the indicated convention.

With the four local archives and NumPy, run `python -B -m airwatch.projection_vector_component_study ARCHIVE_ROOT`. The [constructed tests](../airwatch/test_projection_vector_component_study.py) check rank loss, missing observations, recovery of constant shifts and the requirement for a new observation. An independent calculation solved for the ordinary weights by QR factorization and the minimum variance weights by imposing the two linear constraints directly. Propagating the independent innovations through these weights reproduced all 72 groups and the four width summaries. This checks the computation on the same simulated histories. Field performance remains unmeasured.
