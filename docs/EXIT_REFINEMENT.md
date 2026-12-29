# Refining engine centers on the two real recordings

**A local grayscale refinement improved apparent engine spacing on both videos. It did not correct a single wrong pair.** At the stricter localization tolerance the number of correct pairs increased from 11 to 17 in Birmingham and seven to 12 in Bucharest. Large errors remain when the detector picks the wrong object.

[All methods and error tails](metrics/exit_refinement.csv) · [Refinement code](../airwatch/exit_centers.py) · [Replay](../airwatch/exit_study.py) · [Manual reference and recording credits](REAR_PAIRS.md)

## Relative scale

For each exposure use the same first-ranked candidate from the [full-frame search](REAR_PEAKS.md). Move each endpoint independently toward the center of a nearby dark region. A successful strict localization requires both endpoints to be within 5% of the reviewed engine separation. Each recording has 19 scorable exposures. The spacing MAE below is mean absolute percentage error over all issued scorable pairs. The last column fixes the subset to the original 10% successes.

| Clip | Center method | Within 5% | Within 10% | Spacing MAE | MAE on original successes |
|---|---|---:|---:|---:|---:|
| Birmingham | Original | 11 | 17 | 4.99% | 3.60% |
| Birmingham | Axial | 16 | 17 | 3.54% | 1.62% |
| Birmingham | Ring | 17 | 17 | 3.07% | 1.17% |
| Bucharest | Original | 7 | 12 | 23.26% | 4.63% |
| Bucharest | Axial | 11 | 12 | 21.35% | 1.86% |
| Bucharest | Ring | 12 | 12 | 21.29% | 1.54% |

The ring method improved spacing on 15 of the 17 original Birmingham successes and ten of 12 Bucharest successes. Its 95th-percentile absolute spacing error across all Birmingham predictions **rose** from 15.48% to 19.08%. On Bucharest it remained above 62%. After requiring the [original three-frame confirmation](REAR_PEAKS.md), ring spacing MAE was 3.18% on 17 issued Birmingham pairs and 8.83% on 13 issued Bucharest pairs. Two wrong pairs remained in each recording.

The inverse-spacing metric compares reviewed spacing divided by estimated spacing with one. The ring method's inverse-spacing MAE was 52.47% across all 19 Bucharest pairs. A small predicted spacing can imply a large apparent range error. There is no independent range, camera calibration, attitude or absolute position truth in this check. Do not convert these percentages into metre accuracy.

## Procedure and timing

The two sequences contain 829 processed exposures at 480 pixels wide. The Birmingham template exposure is excluded. A single reviewer supplied approximate engine exit centers on 38 scorable exposures. Four further Birmingham and five Bucharest exposures remain uncertain. The runs reuse familiar clips. The ring rule is an exploratory comparison.

For each proposed engine, sample a local grayscale patch with 80 steps per initial engine separation. Test dark contrast with a median background, four axial neighbors or eight neighbors around a ring. The ring method uses the third-lowest neighboring intensity, allowing two dark neighbors. Weight the center by squared positive contrast above one quarter of its local peak and by proximity to the initial location. The search is limited to 10% of the initial separation. Leave a center unchanged on insufficient contrast or at the edge. These corrections do not feed back into earlier selection.

The ring update took 0.48 ms at p95 on Birmingham and 0.37 ms on Bucharest, on one OpenCV thread. This covers the extra step for a single candidate. Full-frame search, decoding and display are separate costs. All five methods were run on each exposure, rotating order. No live detector was replaced.

## Reproduction

```powershell
python -B -m airwatch.exit_study Results/axial.sqlite Results/peaks.sqlite Results/peak-study.sqlite Results/first.webm Results/second.ogv Results/exit-refinement.sqlite Results/exit_refinement.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_exit_centers
```

Pass the two original clips in Birmingham, Bucharest order. The local archive verifies source hashes, time order, candidate ranks and OpenCV version. The four tables retain exposure and confirmation status, 4,145 outputs in pixels with per-endpoint reasons and service time, review eligibility, and 190 scorable method pairs. A missing review is unscored. A missing or unconfirmed candidate is distinct from an error. The CSV repeats service times for the two selection modes because the same refined outputs are reused.
