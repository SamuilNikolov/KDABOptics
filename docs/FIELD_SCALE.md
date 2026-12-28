# How well does a tracked box preserve apparent size?

**Width was the most consistent of three simple measures on this one real approach.** After a short calibration, detector width disagreed with the measured main-wheel spacing by a median of 7.58%. Fitting a trailing trend brought that to 7.33%. Large differences in apparent growth became slightly worse with the trend. I would keep wheel and landmark measurements alongside detection boxes in the next trial.

[Six paired methods](metrics/field_scale.csv) · [Measurement code](../airwatch/field_scale.py) · [Unknown zoom and position](FOCAL_AMBIGUITY.md)

## What was compared

Use one selected approach in the [local field dataset](ANALYSIS_DATA.md). Of 449 tracked boxes, 200 share a frame with a wheel-spacing measurement. Keep all 249 unmatched rows. Use the first two seconds of the box series to establish the median ratio of wheel spacing to each size measure. This takes 20 pairs. Freeze each ratio for the remaining 180 matched observations.

Compare pixel width, height and the square root of box area. After looking at the three raw measurements, test a trailing one-second trend on each. The trend takes the median pairwise slope of log size over time and the median intercept at the latest exposure. Fewer than five observations or an adjacent gap over 160 ms causes a fallback to the raw value. Each variant reuses the calibration of its corresponding raw measure. Changes in aspect, lens behavior and detector boundaries can affect these measures differently.

| Image measure | Median absolute difference | 95th percentile | Frames over 5% | Opposite growth sign |
|---|---:|---:|---:|---:|
| Width | 7.58% | 11.46% | 136/180 | 1/170 |
| Height | 7.99% | 19.66% | 121/180 | 25/170 |
| Square root of area | 7.81% | 14.04% | 148/180 | 12/170 |
| Width trend | 7.33% | 11.36% | 134/180 | 1/170 |
| Height trend | 8.01% | 20.61% | 123/180 | 26/170 |
| Square root of area trend | 7.97% | 14.15% | 144/180 | 12/170 |

The error percentage is 100 times the difference between the estimated and observed wheel spacing divided by observed spacing. The timing check compares log size change per second with log wheel-spacing change per second. Use the prior observation nearest one second earlier, within 55 ms. Both endpoints must lie outside calibration and both must have wheel measurements. This leaves 170 overlapping intervals. The median absolute growth disagreement decreased from 0.01591 to 0.01463 per second for the width trend. The 95th percentile increased from 0.04822 to 0.05163 per second.

## Limits and reuse

A [second real pass](INTAKE_SPACING.md) tests these same six rules against engine separation, including a visual review of false matches after a gap.

The detector and wheel measurements share the same imagery. The wheel extraction also uses an aircraft region. Optical changes, aspect and occlusion can influence both. The reference is a second image feature with its own errors. The percentages above cannot be read as range, speed or ADS-B errors. No UTC alignment or flight reports enter this calculation. Repeating six rules on one approach yields a development comparison on one passage. No live defaults changed.

```powershell
python -B -m unittest airwatch.test_field_scale
python -B -m airwatch.field_scale Results/measurements.sqlite Results/field-scale.sqlite Results/field_scale.csv
```

The private version 2 database records all 2,694 method and frame rows. It retains the source and program digests, clip-relative time, measurement in pixels, calibration stage, frozen factor, wheel reference, estimate, error and the actual earlier frame and time interval used for growth. A missing reference or missing interval stays null. Join to the source by database digest and frame within the single clip. Keep private data out of the public summary.
