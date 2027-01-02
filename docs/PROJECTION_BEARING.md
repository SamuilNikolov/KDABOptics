# How much of a 25 m discrepancy can the camera measure?

**The estimated lateral discrepancy had a median of +24.55 m for a 25 m shift to the right and −24.99 m for a shift to the left.** This result applies to 11,102 usable windows from 15,840 scheduled comparisons. The reports indicated motion toward the camera in every usable window. This narrow range of directions made a signed distance from the observed bearing a close approximation to a cross-track discrepancy.

[Analysis plan](PROJECTION_BEARING_PLAN.md) · [Estimates](metrics/projection_bearing.csv) · [Sign errors](metrics/projection_bearing_signs.csv) · [Measurement](../airwatch/projection_bearing.py) · [Replay](../airwatch/projection_bearing_study.py) · [Error audit](../airwatch/projection_bearing_audit.py)

## What is observable

Consider the vertical plane through the camera and its observed image ray. A report can be several kilometers from the camera and still lie exactly in this plane. The horizontal distance from the report to the plane can be measured without finding the aircraft's distance along the ray.

Write the horizontal unit bearing as $b=(b_E,b_N)$ and the horizontal components of the report relative to the camera as $(E,N)$. Then

$$
z = b_N E - b_E N = \sqrt{E^2+N^2}\,\sin(\alpha_\mathrm{report}-\alpha_\mathrm{camera}),
$$

where azimuth is measured clockwise from north. Both forms use the reported position. Neither requires optical range. For each usable four-report window we averaged the signed distances on the [original pairs](REPORT_PROJECTION.md). The original inclusion test still uses the full three-dimensional report. No warning threshold entered the distance calculation.

For a receding aircraft, a rightward change relative to near-radial travel gives a positive distance. For an approaching aircraft, the sign reverses. We therefore reversed the mean if the horizontal displacement between the first and last included reports projected negatively onto the average of the observed unit bearings. An undefined bearing or a zero projection precludes this estimate. The sign convention uses only the noisy reported positions and optical bearings. It can fail for a crossing, a turn, or an erroneous sequence of reports.

The distinction matters when comparing displacements. Write $s$ for this sign, $\bar z$ for the original mean and primes for the displaced case. The difference is

$$
s'\bar z'-s\bar z = s'(\bar z'-\bar z)+(s'-s)\bar z.
$$

The projection formula in Section IV-D describes the first term for fixed pairs. It gives the entire change only when the second term vanishes. For the shared timing correction, all four 25 m comparisons retained the same reports on all 11,102 usable Guarded windows. Each inferred motion remained approaching. Hence none of the 188 incorrect leftward signs came from reversing the inferred direction of travel. The [numerical check](../airwatch/test_projection_bearing.py) also constructs a case in which the raw distances stay fixed but the sign reverses.

The [two-component fit](PROJECTION_VECTOR.md) uses the raw distances before that reversal. It requires three usable windows and estimates one constant vector per replay. Its uncertainty axes in [the reference calculation](PROJECTION_VECTOR_LIMITS.md) follow the mean true bearing. The aircraft course can differ from either axis.

## Comparison with the injected cross-track component

Guarded with the shared timing correction. Each row uses 11,102 windows. The lateral target is zero for a forward or backward change. Errors are relative to the injected component. They include the original simulated report errors, timing and optical errors and the difference between the normal to the camera bearing and the normal to the aircraft's course.

| Report change | Median estimate, m | Median absolute error, m | 90th percentile absolute error, m | Mean absolute error, m | Correct sign |
|---|---:|---:|---:|---:|---:|
| Unchanged | −0.22 | 1.67 | 4.22 | 2.87 | — |
| 25 m right | +24.55 | 1.68 | 4.20 | 2.89 | 11,102 |
| 25 m left | −24.99 | 1.69 | 4.21 | 2.87 | 10,914 |
| 25 m ahead | −1.60 | 3.64 | 6.96 | 4.58 | — |
| 25 m behind | +0.90 | 3.16 | 6.57 | 4.30 | — |

The 188 wrong signs for leftward shifts all occurred on one recording. These windows contributed 33.5% of the sum of absolute errors for that condition. All 188 included at least one anchor flagged in the [simulator proximity audit](PROJECTION_ANCHORS.md). The flag required a separation of at least half the measured box width or eight pixels, whichever was larger. It cannot establish an identity error. We retained every such observation.

For a rightward shift, giving the nine passages equal weight increased the mean absolute error from 2.89 to 4.36 m. Omitting one passage at a time gave 1.96 to 4.68 m. The 96 report histories per recording repeat the same images. These ranges measure influence on this sample.

The median paired change from the original estimate was +24.80 m for the rightward shift and −2.48 m for the forward shift. Each difference uses the same reports and anchors twice, which cancels shared errors. A live estimate has no paired control. Its absolute error cannot be inferred from that difference.

With the receipt time used directly, rightward median absolute error rose to 3.35 m over 11,112 windows. With 100 ms of additional hidden age it was 1.71 m over 11,102. Silhouette yielded 1.93 m at the shared correction, with a much larger 90th percentile of 12.21 m. Coverage and tracks can change across these comparisons.

## Reproduction

The [tests](../airwatch/test_projection_bearing.py) cover both travel directions, signs, rotation, incomplete windows, zero radial movement, missing bearings, weighting and the original support counts. The study checks all original masks and image residuals. A second calculation intersected two pixel planes to obtain the bearing and used the azimuth formula above. It agreed on all 633,600 window outcomes across two profiles, four timing settings and five conditions, including missing estimates. The largest finite disagreement was below one millionth of a meter. All 40 aggregate rows were recomputed separately.

The private study archive retains the original recording links, exposure slots and reasons, horizontal bearings, four-bit packet masks, per-report distances, projected travel and signed estimates. The parent archives preserve the recorded images' provenance, geometry, random draws, conditions and report histories. The two CSVs contain only aggregates. Choose fresh output paths and a future UTC deadline.

```powershell
python -B -m unittest airwatch.test_projection_bearing
python -B -m airwatch.projection_bearing_study Results/report-projection.sqlite Results/pixel-clock.sqlite Results/bearing.sqlite Results/projection_bearing.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m airwatch.projection_bearing_audit Results/report-projection.sqlite Results/bearing.sqlite Results/projection_bearing_signs.csv
```

These simulations provide no estimate of three-dimensional position accuracy in the field. A discrepancy along the observed ray can remain invisible. The original model training motion overlaps all nine passages.
