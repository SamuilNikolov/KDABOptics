# Can box growth measure slant range?

**The best Guarded size rule on the four reserved passages still missed true slant range by more than 20 m in 1,475 of 1,756 checks in the fixed view.** The median absolute error was 57.32 m. Applying an unreported change of focal scale to the measured boxes increased median percentage error from 3.56% to 9.36%. This is after using known ranges during the first two seconds of each track to calibrate its scale.

[All six size rules](metrics/size_transfer.csv) · [Paired detectors and aspect groups](metrics/size_pairs.csv) · [Field results](INTAKE_SPACING.md) · [Implementation](../airwatch/size_transfer.py)

## Comparison across methods

Use the frozen size measures from the [first field study](FIELD_SCALE.md). The reference in simulation is inverse slant range in reciprocal kilometers. Apply each recording's initial median ratio to subsequent size measurements and invert the result to obtain meters. The table reports the median absolute percentage difference from camera-to-aircraft slant range. The same 1,756 evaluation times enter all Guarded columns.

| Size measure | Fixed A | Registered B | A with extra zoom | B with extra zoom |
|---|---:|---:|---:|---:|
| Width | 3.78% | 4.40% | 9.01% | 8.92% |
| Width trend | 3.56% | 4.04% | 9.36% | 9.29% |
| Height | 5.30% | 7.71% | 9.97% | 8.73% |
| Height trend | 4.89% | 7.36% | 10.36% | 8.93% |
| Square root of area | 4.54% | 5.25% | 9.35% | 8.05% |
| Square root trend | 4.36% | 5.07% | 9.68% | 8.45% |

For the recorded width trend, weighting passages equally by taking the median of the four passage medians gave 3.62% in A and 3.79% in B. The one-second log-growth discrepancy in A fell from 0.03564 to 0.03123 per second with trending over 1,549 overlapping intervals. With added zoom it was 0.08076 per second. Smoothing cannot distinguish motion from focal change.

### Same ticks, different detectors

Among the 25 reserved recordings per profile, Guarded had 19 with evaluation data. Five had fewer than five calibration pairs and one ended within calibration. Silhouette had 11 with evaluation data and 992 evaluation ticks. The models have **934 shared evaluation ticks** from 11 recordings and four passages.

| Recorded width trend, shared times | Silhouette median absolute error | Guarded median absolute error |
|---|---:|---:|
| Fixed A | 29.92 m, 1.93% | 45.59 m, 2.41% |
| Registered B | 39.17 m, 2.29% | 80.80 m, 4.73% |

These results apply to size estimation after the stereo tracker selected its target. The geometric [two-view position comparison](WEATHER_RESULTS.md) asks a different question. Neither size rule independently establishes absolute location. Slant range and along-runway displacement have different directions. The 20 m check above describes the scale of the error only.

### Angle coverage

The aircraft were generally coming toward the cameras. Aspect is the signed horizontal direction from the aircraft to the camera, relative to simulated horizontal velocity. No evaluation frame fell within 30 degrees of broadside. In view A the Guarded width trend gave 2.53% median absolute difference at 5 to under 10 degrees and 5.77% at 10 degrees or more. Those groups had very different distances and passage counts. Keep angle and range together before drawing conclusions about aspect. Broadside and retreating passes still need acquisition.

## Controls and limitations

1. Recover the original causally selected optical track from each matched detector trace. Use the same 131 scheduled ticks per recording as the [weather comparison](WEATHER_RESULTS.md). Require a supported track and a current paired detection. Preserve the difference between no position and a position carried without a current pair. Each detector sees 55 recordings from nine simulated passages.
2. Reserve arrival including its raised view, crossing, climb and the DA42 roll for evaluation. The other five passages form the development group. No trajectory spans both groups. This is a retrospective partition of previously studied recordings. The size rules were already defined on field imagery. Initial calibration in each view uses the first two seconds from its first valid size observation and requires five pairs. No subsequent range can update that factor.
3. Camera A used fixed images. B used the original moving images followed by registration before detection. The separate zoom stress multiplies both measured dimensions by the recorded motion recipe's focal multiplier, ranging from about 0.903 to 1.095. This deliberately isolates uncorrected size scaling on identical detections. It does not capture new missed detections, blur, clipping or other image changes caused by optical zoom. Dividing by the exact multiplier would recover the original inputs by construction.
4. Both profiles use the same underlying camera geometry and weather. Earlier observations contributing to trends can differ even on matched evaluation ticks. No type label, assumed wingspan or radio position enters the size estimate. The result requires initial known distances and cannot initialize a real camera from video alone.

## Reproduction

```powershell
python -B -m airwatch.size_transfer Results/grid.sqlite Results/Matched.sqlite Results/MatchedModels Results/Weather.sqlite Results/WeatherModels Results/size.sqlite Results/size_transfer.csv
python -B -m airwatch.size_pairs Results/size.sqlite Results/size_pairs.csv
python -B -m airwatch.check_size_transfer
python -B -m unittest airwatch.test_size_transfer
```

The local version 1 database retains 28,820 per-eye opportunities and 163,176 per-method records, including calibration. Use recording ID, tick and eye for the input, adding focal condition and method for the estimate. Recording digests link each detector to the same source, start, sky and seed. Trials preserve failed calibration and missing tracks. Pixel positions use the saved cropped camera frame. The focal multiplier is dimensionless. Missing angle groups have no row in the paired table. In the six-method table, broadside counts of zero have blank errors.
