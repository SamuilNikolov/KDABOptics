# A single calibrated camera is much more sensitive to lateral displacement

**A 25 m shift to the right triggered a warning on all 11,102 usable Guarded windows. The same distance forward triggered 1,625 warnings.** With no displacement, 756 already warned. For the forward case, 920 previously silent windows started warning and 51 previous warnings disappeared. Keeping the same camera, timing, packet draws and optical measurements isolates the effect of changing the reported coordinates.

[Protocol frozen before replay](PROJECTION_PLAN.md) · [All 264 groups](metrics/report_projection.csv) · [Core calculations](../airwatch/report_projection.py) · [Archive builder](../airwatch/report_projection_study.py)

## What the camera could judge

A [signed bearing measurement](PROJECTION_BEARING.md) used the same comparisons to quantify the discrepancy in meters. Median estimates at 25 m right and left were +24.55 and −24.99 m. The viewing direction was close to the course axis throughout this sample.

A [camera A replay](SINGLE_SCHEDULE.md) reproduced every recorded frame output on the original schedule. Using all available camera A exposures increased Guarded coverage by nine windows and left the main directional result intact.

The [retrospective geometry analysis](PROJECTION_GEOMETRY.md) found that every course axis was within 12.39° of the viewing line at the three reference times. A 25 m displacement along that axis usually projected below the fixed cutoff.

The [step and ramp study](PROJECTION_ONSET.md) measures time to a first warning after an initially unshifted interval. The results below instead describe independent scoring of each four-report window, with a constant displacement throughout the replay.

The [coverage audit](PROJECTION_SUPPORT.md) separates unavailable optical locks, packet loss, missing observations and projected reports outside the camera image. At 100 m rightward, 3,208 previously usable windows lost support and 1,607 more changed their included reports.

The [threshold and passage analysis](PROJECTION_THRESHOLDS.md) measures the cost of reducing the false-warning rate. No tested shift met all three coverage and warning criteria through the largest displacement.

The primary result uses the shared delay estimate, the fixed five-unit threshold and 1 Hz reports. There are 15,840 scheduled windows per row. Every usable window at 25 m had the same packet mask as its corresponding unshifted control. Percentages use the exact count shown in their column header or label. Positive right is relative to the aircraft's course.

| Guarded report change | Warnings / 15,840 scheduled | Warnings / 11,102 usable | Newly triggered | Cleared |
|---|---:|---:|---:|---:|
| Unchanged | 4.8% | 6.8% | 0 | 0 |
| 25 m behind | 9.5% | 13.6% | 809 | 53 |
| 25 m ahead | 10.3% | 14.6% | 920 | 51 |
| 25 m left | 69.9% | 99.7% | 10,346 | 28 |
| 25 m right | 70.1% | 100.0% | 10,346 | 0 |

An unchanged report is still subject to simulated measurement errors, packet loss and uncertainty in measurement time. The [optical anchor](OPTICAL_PROVENANCE.md) estimates the projection of the simulator position. A real antenna may have a different reference point. A warning indicates a geometric inconsistency under the chosen rule. Its cause is unidentified. A shift along a viewing ray can leave the projection unchanged. Along-track is not necessarily along the viewing ray, and these results depend on the sampled approach and departure geometries.

The 55 recording pairs cover 11 camera configurations, five skies and nine underlying passages of five simulated aircraft seeds. The 96 simulated packet histories per recording repeat these passages. Window counts describe **coverage over these recordings** and cannot be treated as independent field trials.

## Association and timing

The primary selection uses only camera A observations in the opening two seconds. Neither aircraft identity, ADS-B data nor camera B chooses the target. Each profile committed on 40 of 55 recordings. Guarded had 15 ties. Silhouette had five ties, nine empty prefixes and one short track. A single target was intended by the framing. This protocol does not resolve multiple identities in general. The paired capture schedule can still determine which A exposures were available.

| Profile and clock | Usable | False at 0 m | Warned +25 m forward | Warned −25 m backward |
|---|---:|---:|---:|---:|
| Silhouette, shared | 11,195 | 1,762 | 2,513 | 2,381 |
| Guarded, shared | 11,102 | 756 | 1,625 | 1,512 |
| Guarded, receipt time | 11,112 | 1,189 | 893 | 3,426 |
| Guarded, exact nominal age | 11,086 | 738 | 1,646 | 1,488 |
| Guarded, additional hidden 100 ms | 11,102 | 770 | 1,380 | 1,720 |

The shared timing estimate comes from [separate simulated turns](PIXEL_CLOCK.md). Shifting the target clock by another 100 ms reduced the forward warning count by 245 and increased the backward count by 208. The two profiles can select different objects and different exposures. A higher number of shifted warnings alone need not mean better performance.

The post-hoc anchor proximity audit found 698 of 37,823 Guarded nominal comparisons and 4,350 of 38,109 Silhouette comparisons outside the intended half-width or eight-pixel tolerance. This diagnostic is not used to filter the results. Median nominal pixel separation was 26.92 versus 29.45 px, respectively. Median angular separation was 2.35 versus 2.56 mrad. These are repeated report observations, not estimates of object detector precision or an identity confusion matrix.

## Reproduce

```powershell
python -B -m unittest airwatch.test_report_projection
python -B -m airwatch.report_projection_study Results/pixel-clock.sqlite Results/grid-fit.sqlite Results/frozen-pairs.sqlite Results/vectors.sqlite Results/original/manifest.json Results/expanded/manifest.json Results/report-projection.sqlite Results/report_projection.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The two manifests are for the paired detector replays. Their capture subfolders hold the private motion traces. The study checks all 110 trace hashes and the camera and upstream archive configuration. The [predefined rule](PROJECTION_PLAN.md) compares the magnitude of the mean report-minus-anchor pixel vector divided by focal length and multiplied by 1,000 with a threshold of five. Exact angular error is stored separately.

Local v1 data dictionary, using `turn_study.unpack` with little-endian arrays:

* `views` holds the recording and passage links, lens calibration, available exposure mask (480 bytes), detector profile, signatures and selection status. `observations` stores all resulting post-lock anchors, centers and dimensions in pixels, and optional type calls.
* `checks` holds a 96 × 12 int16 exposure slot with −1 for absent, a uint8 reason code, two float64 nominal errors per scheduled observation (px, mrad), float64 slant range in metres for the simulation audit and uint8 proximity codes. Combine the base reason with each trial's outside-image mask. The base reason excludes projection status.
* `trials` holds 96 × 3 × 2 float64 mean scaled residual vectors, 96 × 3 uint8 validity masks with bit 0 for the earliest report and 96 × 12 uint8 outside-image flags. Undefined residuals are NaN. Reconstruct individual projections from the parent packet arrays by passage and the stored slot and lens. A matched comparison requires identical packet masks and at least two usable reports.
* An independent calculation using direct pinhole coordinates reproduced every projection mask, residual vector and paired warning count for all 14,520 treatment records. The test did not simulate inference deadlines or a physical receiver. No live behavior changed.
