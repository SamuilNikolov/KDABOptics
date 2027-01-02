# Two accuracy questions at the same first warnings

For a 25 m rightward shift, the median absolute error was **1.76 m** when the target was the imposed component alone and **0.37 m** when the target included the original position error. The camera, estimate and warnings were identical. The second comparison credits the observer for measuring an error already present in the report. It does not show that the system improved.

[Analysis plan](PROJECTION_NORMAL_REFERENCE_PLAN.md) · [Paired counts](metrics/projection_normal_reference.csv) · [Signed distributions](metrics/projection_normal_reference_summary.csv) · [Public calculation](../airwatch/projection_normal_reference.py) · [Archive replay](../airwatch/projection_normal_reference_study.py)

## What is being measured?

The [first comparison](PROJECTION_NORMAL.md) tested recovery of an added shift. The [rooftop protocol](ROOFTOP_DISTANCE.md) asks how far the report differs from the aircraft at the epoch represented by that report. Both use a single horizontal component across the observed bearing. Neither recovers range. For example, a 25 m forward shift projected to a median magnitude of 3.79 m in the forward warning sample.

We used the original Guarded tracks from 55 recordings of nine simulated development passages. Track selection used images alone. Each recording used 96 report histories shared across recordings of its passage. We retained the 1 Hz schedule, shared correction from other aircraft, losses, position noise, threshold and first warning in each stream. We included isolated pairs from earlier windows. A reference position never selected a track or a warning.

Write $F$ for the [signed projection over the observed pairs](PROJECTION_NORMAL_REFERENCE_PLAN.md#define-the-targets), $\mathbf r_m$ for the simulated aircraft positions at the sampled report epochs, $\mathbf r_e$ for positions at exposure, $\mathbf c$ for the camera location, $\mathbf h$ for the imposed change and $\boldsymbol\eta$ for the original report noise. The two targets are $F(\mathbf h)$ and $F(\mathbf h+\boldsymbol\eta)$. Subtracting each from the measured distance gives

$$
\begin{aligned}
e_{\rm shift} &= e_{\rm report}+F(\boldsymbol\eta),\\
e_{\rm report} &= F(\mathbf r_e-\mathbf c)+F(\mathbf r_m-\mathbf r_e).
\end{aligned}
$$

The quantity $e_{\rm report}$ is the error in **estimating** the report discrepancy. It is not the position error of the report. On fixed pairs it depends on the observed rays and the aircraft trajectory. Noise and imposed displacements can still change which pairs contribute by changing when a warning occurs.

## Within 5 m at the first warning

Each stream contained 5,280 scheduled replays. In each, 1,441 had no usable window. Quiet replays had a usable window but no warning. The four rightmost columns partition first warnings by which targets were within 5 m of the measurement. The control had no added shift.

| Stream | Quiet | Warnings | Both | Shift only | Report only | Neither |
|---|---:|---:|---:|---:|---:|---:|
| Control | 3,237 | 602 | 483 | 0 | 23 | 96 |
| Forward | 2,741 | 1,098 | 966 | 0 | 36 | 96 |
| Right | 0 | 3,839 | 3,574 | 0 | 169 | 96 |
| Left | 0 | 3,839 | 3,574 | 0 | 169 | 96 |

All 96 errors above 5 m against the report target also exceeded 25 m under both definitions in each stream. **The same 96 histories of one recording accounted for every such case.** The lateral streams used identical observations. A direct check after the comparison matched the histories, first warnings and pair membership to the [earlier ellipse analysis](PROJECTION_VECTOR_OVERLAP.md). Of these histories, 94 first warned at 6 s and two at 10 s. They reused 46 exposures. The recording cannot be treated as 96 independent examples of an optical failure.

The following percentages use both denominators. The scheduled rate counts a warning with a measurement within tolerance as one event. The final column gives the range of the rate among warnings when each passage and all its recordings are omitted in turn. These ranges describe sensitivity to the nine passages.

| Stream | Target | Within 5 m | Per warning (%) | Per scheduled replay (%) | Omission range (%) |
|---|---|---:|---:|---:|---:|
| Control | Shift | 483 | 80.23 | 9.15 | 76.56–95.43 |
| Control | Report | 506 | 84.05 | 9.58 | 80.08–100.00 |
| Forward | Shift | 966 | 87.98 | 18.30 | 85.93–96.40 |
| Forward | Report | 1,002 | 91.26 | 18.98 | 88.84–100.00 |
| Right | Shift | 3,574 | 93.10 | 67.69 | 91.84–95.39 |
| Right | Report | 3,743 | 97.50 | 70.89 | 96.67–100.00 |
| Left | Shift | 3,574 | 93.10 | 67.69 | 91.84–95.39 |
| Left | Report | 3,743 | 97.50 | 70.89 | 96.67–100.00 |

The 602 control warnings remain false alarms for the simulated task of detecting an added shift. A small estimation error on such a warning says nothing about whether that warning was warranted. The 5 m criterion is descriptive.

## Error in meters

The first two columns of numbers give median absolute targets. Each error column gives the signed median, median absolute error and 90th percentile of absolute error, in that order. We interpolated at zero-based rank $(n-1)p$ before rounding.

| Stream | Shift target | Report target | Shift error | Report error |
|---|---:|---:|---:|---:|
| Control | 0.00 | 1.38 | 0.77 / 1.82 / 75.65 | 0.18 / 0.45 / 76.81 |
| Forward | 3.79 | 4.67 | 0.89 / 1.57 / 6.61 | 0.13 / 0.34 / 1.16 |
| Right | 24.84 | 24.94 | −0.08 / 1.76 / 4.41 | −0.14 / 0.37 / 1.15 |
| Left | 24.84 | 24.73 | −0.08 / 1.76 / 4.41 | −0.14 / 0.37 / 1.15 |

The next table uses the same three statistics for each term in the equations. Image is the signed distance of the aircraft origin from the measured rays at exposure. Motion resolves the change in position between exposure and report epoch on those rays. Noise is the contribution of the original simulated horizontal position errors.

| Stream | Image (m) | Motion (m) | Noise (m) |
|---|---:|---:|---:|
| Control | 0.14 / 0.18 / 75.93 | −0.01 / 0.31 / 0.70 | −0.04 / 1.38 / 3.77 |
| Forward | 0.12 / 0.15 / 0.98 | −0.01 / 0.28 / 0.65 | 0.49 / 1.25 / 3.83 |
| Right | −0.20 / 0.27 / 0.99 | 0.08 / 0.28 / 0.65 | 0.11 / 1.60 / 3.98 |
| Left | −0.20 / 0.27 / 0.99 | 0.08 / 0.28 / 0.65 | 0.11 / 1.60 / 3.98 |

The signed identity holds on individual prefixes. These quantiles do not add. The image term includes any association or anchor error, and the warning selects a different distribution in each stream. The small typical motion contribution on these nearly radial approaches cannot bound the effect of delay along the line of sight.

## Comparison with a constant zero

Here zero estimates the **report** component at the same first warning. The final two columns compare absolute errors directly, including pairs on the same side of the tolerance. There were no ties.

| Stream | Both within 5 m | Measured only | Zero only | Neither | Measured closer | Zero closer |
|---|---:|---:|---:|---:|---:|---:|
| Control | 484 | 22 | 95 | 1 | 425 | 177 |
| Forward | 578 | 424 | 72 | 24 | 995 | 103 |
| Right | 0 | 3,743 | 0 | 96 | 3,743 | 96 |
| Left | 0 | 3,743 | 0 | 96 | 3,743 | 96 |

For forward shifts, zero fell within 5 m in 650 of 1,098 warnings against the report target, compared with [all 1,098](PROJECTION_NORMAL.md#would-reporting-zero-also-meet-the-criterion) against the imposed component alone. The same measurement was closer than zero to the report target in 995 warnings (90.62%). These are conditional comparisons. Only 1,098 of the 5,280 forward replays warned.

The [control comparison](PROJECTION_NORMAL_CONTROL.md) shows why the counts above include warnings that also occurred in the unshifted stream. The archive replay below now verifies that joint table as well.

The [reference precision analysis](PROJECTION_REFERENCE_PRECISION.md) checks whether an evaluator could establish the 5 m and strict ranking decisions using independent positions with bounded errors. The same replay now reconstructs these counts as a fourth aggregate file.

## Reproduction

    python -B -S -m airwatch.projection_normal_reference
    python -B -S -m unittest airwatch.test_projection_normal_reference

The [public checks](../airwatch/test_projection_normal_reference.py) reconcile the paired counts with the earlier schedule, signed error bins and reported quantiles. The paired file follows the anonymous passage order in the [original frequencies](metrics/projection_normal.csv). The signed codes are zero or signed magnitudes 1 through 4 for (0, 5], (5, 10], (10, 25] and above 25 m. A dash indicates no warning. Closer compares the measurement and zero against the report target. The summary contains the three quantiles and all nine bin counts per quantity. The bins bound the quantiles but do not determine their exact values.

The [replay](../airwatch/projection_normal_reference_study.py) needs NumPy and six local archives covering report projections, encounter decisions, displacement fits, bearings, report histories and trajectories. It verifies the recorded masks and sampled positions, interpolates the 10 Hz positions at both times, and checks each identity to $10^{-8}$ m. The [constructed tests](../airwatch/test_projection_normal_reference_study.py) cover cancellation, a changing shift, rotation, missing observations and altered history membership.

    python -B -m unittest airwatch.test_projection_normal_reference_study
    python -B -m airwatch.projection_normal_reference_study PATH_TO_ARCHIVES

A separate calculation used angular differences, integer exposure slots, unshifted positions less stored noise at the report epochs and squared error differences for the zero comparison. It reproduced all 487 paired frequencies and 252 signed bin counts. The 84 quantiles agreed with the published values within $10^{-8}$ m. The simulated trajectory used to generate the reports also supplied the reference. No independent field positions entered this analysis.
