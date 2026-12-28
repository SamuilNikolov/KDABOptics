# Can the camera measure the last meter of a landing?

On one real A320neo landing the main tires appeared to descend at **1.15 m/s** over a 0.68 s segment. The fitted line reached the rollout level **53 ms before the first hand-marked tire smoke**. We saw a 0.62 m gap 0.58 s before smoke. The [earlier paint measurement](FLIGHT_RESEARCH.md#what-the-camera-can-support) gave 0.56 m at that instant. That measurement used smoke to set its zero. This one used later wheel observations.

This estimates relative tire clearance. The later reference makes it retrospective. Neither measurement is independent truth. Neither gives the aircraft's pressure altitude or its height against a blank sky. Smoke can lag contact. The recording lacks a calibrated UTC clock and the archive lacks a simultaneous radio sample at touchdown. There is no ADS-B height residual here. At the paint-derived 138.5 kt, 53 ms corresponds to about 3.8 m along the runway. Refining a visual event by milliseconds cannot resolve the much larger [archive timing ambiguity](FLIGHT_RESEARCH.md#can-a-shared-clock-shift-reconcile-the-archive).

## Independent measurements and assumptions

The [ruler](../airwatch/flare_ruler.py) takes a 960-pixel-wide BGR strip. The lower 180 rows of the half-resolution video show the wheels and a distant grass boundary. It fits a long green-to-neutral transition, finds two compact dark tire groups and estimates the lower edge from their central columns. Missing, cropped, ambiguous or strongly inconsistent pairs do not produce a displayed measurement. A second green strip beyond the first initially caused jumps. We changed the line selection to prefer a lower supported boundary after observing those jumps.

For a side view with small camera tilt, the projected separation of the two main wheel groups is approximately the local pixel scale times the [7.59 m track](https://www.airbus.com/sites/default/files/2023-05/Airbus-techdata-AC-A320_0523.pdf#page=46) times the sine of the angle past broadside. We approximate the tangent of that angle by elapsed seconds after broadside divided by 3.4 s. These are the earlier manual aspect estimates from this same flight. They assume constant forward speed and nearly constant lateral position.

At each wheel's horizontal coordinate, subtract the tire bottom row from the grass boundary row and divide by the scale. Subtract the median grounded offset separately for each wheel, then average the two differences. This removes a common vertical image translation. It assumes the **same parallel ground reference** and approximately stable geometry throughout. Runway slope, aircraft roll, taxiway intersections, tilt changes and tire compression can bias it. A green line on the opposite side of the runway does not physically touch the tires.

We manually chose the observation and rollout windows after inspecting this recording. There were 21 usable paired heights in 32 observation frames and six reference pairs in seven later frames. At least five reference pairs and eight observation pairs spanning 0.4 s are required. The common descent line must cross zero inside the sampled interval or at most 0.25 s beyond it. The smoke timestamp is used only for comparison. The **2.9 cm RMS** about the line measures internal fit scatter. Actual vertical error is unknown.

| Change on the same footage | Descent rate | Fitted zero relative to smoke |
|---|---:|---:|
| Original | 1.15 m/s | −53 ms |
| Rollout window moved five frames later | 1.15 m/s | −33 ms |
| Broadside time shifted by ±0.15 s | 1.09–1.21 m/s | −58 to −46 ms |
| Aspect time scale 3.1–3.7 s | 1.08–1.23 m/s | −57 to −48 ms |
| Fixed 47.12 px/m throughout | 1.18 m/s | −89 ms |
| Much later reference after a boundary change | Withheld | Withheld |

In that last trial, the raw gap at the comparison instant became 1.26 m. The later strip had enough observations and low dispersion. Only the time limit on the fitted crossing rejected the sequence. Never use the raw gaps as a validated height stream.

## Weather and reference failures

The [fixed](metrics/flare_fixed.csv) and [adaptive](metrics/flare_adaptive.csv) tests use the same 16 new numerical draws per case. Each pass has 20 approach samples and nine rollout opportunities. A panning pinhole model projects two pairs of dark disks, a colored ground boundary and noise. It varies range, lateral distance, camera roll, focal length and vertical motion. All cases except clear add a linear focal change of ±5.5% per second. The estimator gets pixels, approximate aspect, track and phase windows. The simulator's true clearance and descent rate enter scoring only. The generated targets are deliberately simple and do not reproduce the appearance of aircraft or real weather.

| Pixel test | Fixed heights / 320 | Adaptive heights / 320 | Accepted adaptive descents / 16 | Median adaptive height error |
|---|---:|---:|---:|---:|
| Clear, fixed focal length | 320 | 320 | 16 | 1.2 cm |
| Changing focal length | 320 | 320 | 16 | 1.0 cm |
| Added rain streaks | 6 | 308 | 16 | 1.1 cm |
| Warm horizontal glare | 0 | 319 | 16 | 1.1 cm |
| Obstruction every third sample | 208 | 208 | 16 | 1.1 cm |
| Background shifts by 7 m | 320 | 320 | 16 | 9.7 cm |
| Background shifts by 44 m | 320 | 320 | 0 | 56.1 cm |
| Wrong aspect time scale | 320 | 320 | 16 | 2.8 cm |

The table counts raw heights even on rejected sequences. The 7 m change moved the estimated crossing by a median **91 ms** while every fit passed. The 44 m change corrupted every height by over 20 cm. A time-window rule on its own cannot ensure a valid ground reference. The simulation uses selected intervals around contact with a known approximate aspect schedule. Its timing results are conditional on that selection.

The adaptive method normalizes local color contrast, estimates a horizontal brightness profile from image percentiles and closes small holes in the wheel mask. It was developed after seeing failures on simpler targets. **The gains did not transfer cleanly.** On the [same real recording](metrics/flare_replay.csv) the adaptive detector gave only 11 of 32 usable source heights. The median absolute change on common frames was 11 cm compared with the fixed method. It fit 1.31 m/s with a zero 26 ms before smoke. Artificial streaks on the real frames gave 16 heights and 1.28 m/s, with the zero 2 ms before smoke. The other three transformed versions failed the sequence requirements. The fixed method failed on all four transformations. These are intensity and streak edits of the same observations, without independent truth or actual rainy footage.

The [two-feature check](SURFACE_REFERENCE.md) found a half-meter change in projected separation at the suspect late reference. It vetoed that interval before calculating heights. A simultaneous change in both references can still pass.

## Reproduction

```powershell
python -B -m unittest airwatch.test_flare_ruler
python -B -m airwatch.flare_trials Results/fixed.csv --start 32 --runs 16
python -B -m airwatch.flare_trials Results/adaptive.csv --start 32 --runs 16 --adaptive
```

For a local recording, [the audit function](../airwatch/flare_replay.py) accepts indexed strips, original presentation times, an aspect array, gear track in meters, separate approach and rollout frame lists and a visual smoke time. The aggregate tables exclude images, annotations, source paths, registrations and flight records. The demo uses the fixed method, leaves gaps during occlusion and labels the later reference. A useful next test is continuous reference identity across a taxiway intersection with separately known ground elevation.
