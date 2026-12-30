# How much did crop width contribute to the DA42 scores?

**On one simulated A320neo flight, Guarded ranked the DA42 first on 406 of 420 individual crops. Replacing just the width with the projected airframe width reduced that count to 109. Replacing just the center raised it to 417.** The smaller width gave the aircraft more space in the classifier input. It also left 113 exposures without a usable outline. The intended A320neo ranked first on 129 exposures.

[Paired design](PILOT_CROPS_PLAN.md) · [Results by mask model](metrics/pilot_crops.csv) · [Implementation](../airwatch/pilot_crops.py) · [Tests](../airwatch/test_pilot_crops.py)

## What changed on the same images

These are the top scores for individual crops, before temporal averaging and release checks. Each row partitions the same 420 exposures. Other includes the C172P and DA62. The two profiles used their own measured centers and widths.

| Profile | Replaced | DA42 | A320neo | B739 | Other | No outline |
|---|---|---:|---:|---:|---:|---:|
| Guarded | Neither | 406 | 9 | 0 | 5 | 0 |
| Guarded | Width | 109 | 129 | 20 | 49 | 113 |
| Guarded | Center | 417 | 3 | 0 | 0 | 0 |
| Guarded | Both | 94 | 148 | 17 | 54 | 107 |
| Silhouette | Neither | 315 | 71 | 0 | 34 | 0 |
| Silhouette | Width | 135 | 140 | 17 | 44 | 84 |
| Silhouette | Center | 321 | 38 | 0 | 61 | 0 |
| Silhouette | Both | 93 | 133 | 17 | 29 | 148 |

After changing only the Guarded width, 298 crops lost a DA42 preference and one gained it. Of the 298, 140 changed to a jet, 109 lost their outline and 49 favored another light aircraft. Across the 307 pairs with scores in both conditions, the median change in A320neo score minus DA42 score was +0.652. The corresponding change after moving just the center was −0.022 across all 420 pairs. Different exposures contribute to these two medians.

The [sampler](../airwatch/refine.py) maps one input width to 64 pixels in a 96 × 56 patch. The [measured width](PILOT_ENVELOPE.md) was nearly twice the projected jet width in the median Guarded observation. The [outline model](../airwatch/shape.py) recenters the selected component while retaining its size. Changing width therefore affects the size presented to the classifier, the image context, the motion pattern and which masks survive. With projected width alone, the first Guarded mask lacked a descriptor on 321 crops and the second on 114. The pair lacked both on 113. This experiment cannot isolate the contribution of the classifier from segmentation.

## Why this did not fix the flight

On the [original track](NEW_FLIGHT_PILOT.md), Guarded released DA42 on all 420 exposures after temporal averaging and filtering. The backup motion branch supplied none of those labels. At this distance the projected envelope was always narrower than the 60 pixel minimum for type release. A high individual score at the projected width would still fail that requirement. The projection used simulator geometry unavailable to the optical detector. No operational change or result on an independent flight follows from this comparison.

## Checks and reproducibility

Both optical replays reproduced all 480 frame records per profile before the reference file was opened. We compared the pixel hashes for each measured crop and the current vote in the primary history with the separate sampler. An additional replay used the original outline step and motion history for each profile. All 3,360 crop outcomes agreed, including missing scores. All 16 aggregate rows were recomputed from paired score vectors. The private archive retains exposure slots, branch scores, masks summarized by area and dimensions, original labels, source hashes and geometry. No ADS-B positions entered this diagnostic.

Run the tests from the project root. The full command requires the original private recording, optical trace, meshes and model weights, a future UTC deadline and unused destinations.

```powershell
python -B -m unittest airwatch.test_pilot_crops airwatch.test_pilot_envelope
python -B -m airwatch.pilot_crops Results/Pilot Results/detections.zlib Results/crops.npz Results/pilot_crops.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```
