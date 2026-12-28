# Can a small zoom hide 40 m of range error?

**Yes, when using apparent wheel spacing alone.** On the [real landing](FLIGHT_RESEARCH.md), the main-wheel separation alone admits two paths **80 m apart** at the trial comparison time. Each requires less than 3% variation from the assumed focal length. Each predicts exactly the same wheel separation in all 629 measured frames and rejoins the original position, speed and acceleration at the end of the approach segment. An additional nose-wheel check favors the original path, but a single pixel of marking bias changes that ranking.

These are constructed alternatives to a conditional, image-based fit. We did not observe the camera changing zoom by this amount. We did not establish either alternative as an actual flight trajectory. This result applies to one horizontal feature in a simplified model. It does not mean the complete images are identical.

[Matched widths](metrics/focal_ambiguity.csv) · [Nose checks](metrics/focal_landmarks.csv) · [One-pixel perturbations](metrics/focal_mark_bias.csv) · [Implementation](../airwatch/focal_ambiguity.py)

## Same predicted widths, different motion

The baseline uses the earlier straight-line optical fit with the same type, effective focal scale, main-gear track, lateral offset and assumed runway axis. The [source and assumptions](FLIGHT_RESEARCH.md#what-the-camera-can-support) describe how the later paint crossing sets scale. We evaluate a prescribed shift at the earlier study's trial timestamp. The test never minimizes the distance to a reported position. The trial time itself depends on the archive alignment.

Let $x$ be horizontal distance along the runway to camera broadside, $d$ the camera's lateral offset and $b$ the distance between main wheels. On the far branch, the [weak-perspective model](../airwatch/axle_range.py) predicts width $w=f b x/(x^2+d^2)$ pixels. Move the aircraft forward by a smooth distance $h(t)$. Its new distance is $y=x-h(t)$. Substituting

$$
f'(t)= f\,\frac{x}{x^2+d^2}\,\frac{y^2+d^2}{y}
$$

preserves the prediction at every exposure. The observed pixel errors are unchanged. All seven paths give **0.406 px RMS** against the measured widths. The raw measurements themselves are noisy.

The example uses normalized time $u$ running from 0 to 1 over the approach. The shape $(1-u)^3(1+3u+6u^2)$ falls smoothly to zero. We scale it to give the specified displacement at the comparison instant. Positive means farther down the runway at that instant. Because the paths converge, a path starting ahead has to travel more slowly on the way back. The table reports the speed **at the probe**, not an average. Maxima are sampled at the 629 frames and probe.

| Position change | Peak focal change | Speed at comparison | Peak acceleration | Later nose error |
|---|---:|---:|---:|---:|
| −100 m | 7.42% | 156.0 kt | 1.80 m/s² | 3.69 px |
| −40 m | 2.96% | 142.6 kt | 0.72 m/s² | 1.82 px |
| −20 m | 1.48% | 138.2 kt | 0.36 m/s² | 1.30 px |
| Original | 0 | 133.7 kt | 0 | 1.06 px |
| +20 m | 1.48% | 129.3 kt | 0.36 m/s² | 1.29 px |
| +40 m | 2.96% | 124.8 kt | 0.72 m/s² | 1.84 px |
| +100 m | 7.39% | 111.5 kt | 1.80 m/s² | 4.10 px |

These are examples of non-uniqueness. The percentages are neither minimum changes nor error bounds. The motion profiles have no aircraft performance or airspeed validation. The large alternatives demand substantial speed changes and give visibly larger nose residuals.

## What a third landmark adds

We used the [earlier three-wheel observations](FLIGHT_RESEARCH.md#can-wheel-geometry-remove-zoom-error). For each path at each of 21 marked times, the projected nose displacement from the main-wheel midpoint is divided by projected wheel separation, then multiplied by the observed separation. This removes focal length and a shared image translation. We fit one constant aspect bias on the first 14 marks and measure RMS error on the last seven. The approach path already used the main wheels across the entire sequence. Only the later **nose coordinates** are held out of this fit. These marks have been studied before.

- Training errors for the −40 m, original and +40 m paths were 1.004, 1.003 and 1.020 px. Fitted biases ranged from −0.72° to −1.15°. With zero aspect bias, even the original path missed later nose locations by 7.82 px RMS.
- Using the marked positions, the original path predicted the later nose coordinates best. Moving all nose marks one native pixel left moved the minimum to +20 m. Moving them one pixel right favored −20 m. Moving just the last seven left or right favored −20 m and +20 m respectively. This is a sensitivity test on a discrete set of paths.
- A real experiment needs an independent scale and camera attitude, synchronized timestamps and a way to validate the extra landmarks. A late ground reference does not determine zoom while the aircraft was against empty sky. A pan can also obscure absolute bearing. This experiment supplies no independent altitude, UTC or navigation fault label.

## Reproduction

From the repository root, run `python -B airwatch/check_focal_ambiguity.py` and `python -B -m unittest airwatch.test_focal_ambiguity`. The first checks the three published summaries. The second uses generated trajectories with independent expected outcomes. For the private replay, call `sensitivity` with presentation timestamps, the fitted station at the **first timestamp**, camera station, optical speed, lateral offset, effective focal length, gear track, trial time, the seven shifts above and measured separations. Times are seconds, geometry is metric and focal length and measurements are pixels. Use `alternate` at those times, select the 21 paired observations, then call `nose_checks` with the same offset, gear track, wheelbase, ordered left, right and nose marks and a split at 14. Perturb the nose coordinates as described above. No images, raw coordinates, timestamps or archive records are in the published tables.
