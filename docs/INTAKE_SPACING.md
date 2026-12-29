# A second field check using engine separation

**The automatic feature tracker lost the aircraft and accepted six wrong pairs after a long gap.** A visual check caught those errors. A one-second timeout withheld all six. With that additional screen, the median disagreement between trended box width and engine spacing was 10.00% on 164 evaluation frames. The same width rule had disagreed with wheel spacing by 7.33% on a [different approach](FIELD_SCALE.md). The aircraft, reference features and viewpoints differ.

[Original and screened results](metrics/intake_check.csv) · [Feature measurement](../airwatch/intake_spacing.py) · [Timeout replay](../airwatch/intake_timeout.py)

## What was measured

Use the Portland departure in the [four-pass study](REAL_PASSES.md#media), with source and attribution there. The original 737-900ER video is by PDX Aviation - HD(ish) Plane Spotting, licensed under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). Analysis involved decoding, grayscale cropping, template matching and local review overlays. No imagery is redistributed. This is a second single recording, from the same airport and contributor as the wheel study, with no independent camera pose, lens log, UTC synchronization or matching report history. It supports an apparent-size comparison only.

Use 240 presentation times, every third frame from 360 through 1077, spanning 12.048–35.972 s. The prior detector supplied 239 boxes. The intake search has a separate fixed region in the image. It uses no detector boxes, scores, reported type or position. Two manually seeded patches in frame 393 supply the templates. That frame falls inside the two-second calibration segment. Processing the start of that segment requires the later template. There is no claim of a live cold start.

Find matched peaks at 11 scales, check separation and vertical alignment, then reject weak or ambiguous pairs. Take the two-dimensional distance in image pixels between centers. Match saved boxes to source frame and presentation time. Apply the six existing [size rules](../airwatch/field_scale.py) unchanged. These include a trailing one-second trend which falls back to the raw measure across large gaps. No later feature sets the calibration factor.

## Where the reference failed

Of 240 samples, 53 were ambiguous before applying any timeout. One of those also lacked a box. Of 187 accepted feature pairs, 17 calibrated each rule and 170 remained for the original comparison. The original width trend had 10.12% median and 22.86% 95th percentile absolute disagreement.

A local visual review covered 12 selected pairs through frame 948 and all six accepted pairs after it. The first 12 were on the two visible intakes. Following a 1.8 s gap the search matched background, fuselage, wing and runway features, sometimes with a high correlation. One image showed a second aircraft close to the tracked aircraft earlier in the sequence. The review was targeted. It cannot establish a success rate on the uninspected frames.

The additional screen stops after more than one second without a valid measurement. A later candidate cannot restart the track. This rule was selected **after** inspecting the failure. Its apparent success requires testing on another recording. The original result and every rejected candidate remain available separately.

| After timeout | Median absolute difference | 95th percentile | Opposite growth sign |
|---|---:|---:|---:|
| Width | 11.33% | 21.29% | 56/146 |
| Height | 17.44% | 32.58% | 68/146 |
| Square root of area | 12.02% | 23.25% | 63/146 |
| Width trend | 10.00% | 20.68% | 54/146 |
| Height trend | 19.57% | 32.68% | 69/146 |
| Square root of area trend | 12.32% | 22.55% | 64/146 |

The width trend disagreed by more than 5% in 140 of 164 frames. Its median absolute one-second log growth error was 0.0752 per second, slightly worse than raw width at 0.0740. Opposite signs use overlapping intervals and exclude ties from the numerator. These percentages cannot be converted directly to range or speed accuracy. Apparent size changes with zoom, perspective, viewing angle, occlusion and measurement noise.

## Reproduce

Recreate the local detection samples following the [original replay](REAL_PASSES.md). Use the verified source WebM, FFprobe, OpenCV and fresh local output names.

```powershell
python -B -m airwatch.intake_spacing Results/b739.webm Results/RealPasses/samples.csv Results/intakes.sqlite Results/raw.csv
python -B -m airwatch.intake_timeout Results/intakes.sqlite Results/timeout.sqlite Results/intake_check.csv
python -B -m unittest airwatch.test_intake_spacing airwatch.test_field_scale
```

The two version 1 databases keep source and implementation digests. Link by source database digest and frame. The first retains proposed center coordinates, score, rejection status and box size. The second checks all original comparisons before reporting both policies. Null values preserve missing measurements and unavailable growth intervals. Use method, frame and policy as the comparison key. The 12 rows summarize the same sequence and are not independent samples.

The [A330 transfer check](RELOCK_TRIAL.md) examines a different approach and reviews what happens when the tracker restarts after a gap.
