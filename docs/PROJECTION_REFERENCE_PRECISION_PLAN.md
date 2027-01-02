# How precise must the reference be to judge a transverse measurement?

A rooftop test may have an independent estimate of aircraft position without knowing the position exactly. Even if the measured discrepancy is within 5 m of the simulated value, the available reference may be too imprecise to establish this. We ask two questions at each first warning.

1. Does the complete error interval lie within the 5 m tolerance, outside it, or across a boundary?
2. Is the measured discrepancy closer to the target than a constant estimate of zero for every value in the interval?

This is an exploratory sensitivity analysis. The [errors with exact simulated positions](PROJECTION_NORMAL_REFERENCE.md) are already known. The calculation changes only the precision available to the evaluator. It does not simulate a new sensor or repeat track selection.

## Observations

Retain the 55 recordings from nine simulated development passages, the original image selection, the shared age correction and all 96 histories of 1 Hz reports per passage. Keep the unshifted stream and each 25 m shift forward, right and left. The histories are shared across recordings of each passage. Each stream has 5,280 scheduled replays.

Freeze the first warning and its [signed transverse measurement](ROOFTOP_DISTANCE.md) on each stream, including earlier isolated pairs. Include warnings already present in the control. Use the actual transverse report discrepancy at the epochs represented by these reports, including the original position noise. Do not select a more favorable warning, change membership, or use reference positions to choose the track.

## Two uses of the same radius

Let $D=\hat d_\perp$, $d=d_\perp$ and $e=D-d$. Let $n$ denote the number of pairs and $q=\|\sum_i\mathbf b_i\|/n$, where each $\mathbf b_i$ is a unit horizontal bearing. For a common horizontal radius $r$ in meters, the [simultaneous reference bound](ROOFTOP_DISTANCE.md#what-independent-reference-positions-supply) is $R=r/q$. It includes timing and registration error. Withhold the comparison if the measurement or axis is unavailable.

* **Centers on truth.** Place every reference center at the simulated position and assign it radius $r$. The inferred interval is $[e-R,e+R]$.
* **All allowed centers.** Allow each center to be anywhere within $r$ of the true point. The center of the inferred error interval can then differ from $e$ by up to $R$. Each such interval has half width $R$. Their union is $[e-2R,e+2R]$ under the disk model.

For one set of pairs, displacing every center by $r$ along its own signed bearing normal attains the upper shift of the interval center. Reversing all displacements attains the lower shift. Interpolation gives every intermediate shift. The construction permits separate displacements at each epoch. A physical trajectory, common timing offset or common survey error may impose tighter constraints. The extremes need not be attainable simultaneously across warnings that share observations.

The factor of two is used only to ask whether a conclusion survives **every possible placement** of the centers before observing them. An actual field comparison uses the supplied centers and the single bound $R$. It must not double the uncertainty of a recorded reference.

## Decision rules

Write $w=R$ or $2R$ for the half width. An estimate is demonstrably within tolerance if $|e|+w\leq5$ m and outside if $|e|-w>5$ m. All remaining cases are unresolved. Touching the limit from outside leaves a possible value within tolerance.

The two estimates share the same target. For a candidate error $x$ in the interval, their squared errors differ by

$$
(x-D)^2-x^2 = D(D-2x).
$$

A positive value favors the measurement. When $D\ne0$, define $a=\operatorname{sign}(D)(D/2-e)$. The measurement is closer throughout if $a>w$, and zero is closer throughout if $a<-w$. Record an exact tie when $D=0$, or when $w=0$ and $a=0$. Otherwise record an unresolved comparison, including equality at a single endpoint of a nondegenerate interval. The same candidate target must be used for both estimates.

For example, let $q=0.6$, $r=0.6$ m, $D=12$ m and $e=4$ m. Centers on truth give $[3,5]$ m. The measurement is within tolerance and closer than zero throughout. Allowing all centers gives $[2,6]$ m. At 6 m the estimates tie. Neither conclusion is guaranteed.

## Planned summaries and checks

Use radii of 0, 0.5, 1, 1.5, 2, 2.5 and 5 m. These values span the descriptive tolerance. They are hypothetical simultaneous bounds, without an assumed instrument, confidence level or error distribution. Store the effective budget in centimeters, equal to $100r$ or $200r$ for the two calculations. Equal effective budgets give the same answer and need only one row.

For each passage and stream report the counts for both questions and the number of estimates that meet both criteria, within tolerance and strictly closer than zero. Show this joint fraction among warnings and per scheduled replay. Give the range of the latter on omitting each whole passage at the 1 m radius. Separate unresolved assessments from inaccurate estimates. Report the unusable, quiet and warning counts alongside the comparison. Never pool streams as independent observations.

Check the zero-radius decisions against the [paired frequencies](metrics/projection_normal_reference.csv). Increasing the budget can remove a strict decision but cannot reverse it. Check the joint counts against both margins, retain the anonymous passage order, and verify equal tolerance outcomes for the two lateral streams. Recompute the aggregate cells independently from the archived bearings and positions. Inspect decisions close to a numerical boundary before publication. Publish no individual records.

The [rules](../airwatch/projection_reference_precision.py) and [constructed examples](../airwatch/test_projection_reference_precision.py) can be checked without private data.

    python -B -S -m unittest airwatch.test_projection_reference_precision

The calculation conditions on observed bearings, timing, association and a particular definition of the aircraft point. It gives no accuracy along the line of sight, identification of a cause or estimate of instrument performance on the roof.
