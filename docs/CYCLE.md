# Can repeated delays masquerade as a persistent shift?

**Yes. Under two 1.5 s delays, the prior camera score responded on 206 of 1,200 unshifted controls. Requiring the plain displacement to exceed 750 ms of travel reduced this to eight.** That change of −16.50 percentage points (paired SE 0.55) repeated the discovery result of 205 to nine on different timing draws. Strict hits changed from 320 to 335 of 2,400 shifts (+0.63 points, SE 0.41). The evidence for fewer false indications is much stronger than the evidence for more accurate detections.

[Independent results by size and offset](metrics/pulse/cycle.csv) · [Discovery results](metrics/pulse/cycle_discovery.csv) · [Try the local comparison](RETURN.md#try-the-local-comparison)

## Where the rule holds

Each entry gives strict hits out of 2,400 shifts followed by control responses out of 1,200. The original path reference and the learned camera score are separate baselines.

| Timing | Path reference | Camera | Margin | Guard | Rescue |
|---|---:|---:|---:|---:|---:|
| Ordinary | 807 / 0 | 324 / 0 | 404 / 0 | 311 / 0 | 366 / 0 |
| Temporary | 303 / 163 | 409 / 11 | 278 / 4 | 341 / 5 | 338 / 8 |
| Drift | 242 / 173 | 343 / 12 | 260 / 7 | 293 / 6 | 302 / 11 |
| Outage | 230 / 106 | 322 / 10 | 209 / 7 | 275 / 4 | 256 / 10 |
| Repeat | 307 / 53 | 320 / 206 | 300 / 4 | 335 / 8 | 347 / 10 |
| Varied | 307 / 63 | 319 / 216 | 306 / 4 | 337 / 5 | 347 / 8 |
| Intermittent | 296 / 66 | 294 / 284 | 305 / 4 | 335 / 7 | 341 / 9 |
| Sustained | 209 / 356 | 228 / 20 | 251 / 5 | 229 / 10 | 288 / 13 |
| Excess | 95 / 95 | 206 / 531 | 203 / 104 | 297 / 133 | 256 / 176 |

With three interruptions the guard gained 1.71 points in strict hits (SE 0.42) over camera and reduced control responses by 23.08 points (SE 0.84). With a single temporary delay, it lost 2.83 points of hits (SE 0.50). The rescue rule recovered some ordinary sensitivity but still fell well short of the path reference. Under two fixed interruptions, 326 of its 347 hits arrived within six seconds. Only two of 434 shifts in the 10–20 m band qualified.

**The 750 ms assumption is consequential.** Beyond the assumed limit the guard still responded on 133 controls and rescue on 176. Even the stricter one-error-scale variant responded on 67. No field guarantee follows from a bound chosen in simulation. All of these screens remain experimental. They cannot identify GPS interference.

## Decision rules

The [earlier comparison](RETURN.md) exposed a failure under two back-to-back delays. The mixed timing model can attribute one timing excursion to the clock and the other to a persistent position shift. These rules check two explanations at the same release. All parameters, cutoffs and optical requirements are frozen. The new rules do not see the actual delay, causal condition, clock jump, target identity or magnitude.

* **Camera** combines position, velocity and optical evidence under the original mixture of timing hypotheses. It returns the mixed estimate.
* **Margin** uses the plain estimate and requires it to exceed 750 ms of travel plus 1.909 times its uncertainty in magnitude. The 750 ms bound is a test assumption.
* **Guard** requires a camera pass, optical support for the plain estimate, matching directions and a plain magnitude greater than 750 ms of travel. It reports the camera model's mixed estimate.
* **Rescue** takes the guard result when available. Otherwise it can accept a full margin pass and its plain estimate. The first qualifying release ends the decision, even if a later one is more accurate.

Strict adds one standard error to the guard. Both requires the camera and contrast screens together with directional agreement. Conditional accepts the guard or the learned contrast. No method combines independent votes. All branches reuse the same observations. The additional rules have no separate 2% calibration.

## Independent test

The discovery replay reuses the 120 timing seeds from the continuous study. The independent test has another 120 seeds on the same ten held clips. Shifts are uniform over 10–65 m in both directions with onset up to three seconds either side of the nominal switch. All arms retain the same losses and delivered exposures. A hidden 100–750 ms state-age increase affects both reported position and velocity. Neither receipt clock records it. Each monitored episode lasts up to 16 simulated seconds, so late recurrences can be truncated.

Repeat introduces two 1.5 s delays separated by 1.5 s of normal ageing. Varied uses independently drawn durations and gap of 0.8–2.4 s. Intermittent adds a third excursion and second gap in the same range. Excess uses the varied schedule with another 300 ms of age, making a 400–1,050 ms increase. This deliberately tests the assumed bound. Other conditions match [the original timing study](REBOUND.md).

Each of 32,400 test histories contributes at most one response per method. A strict hit requires correct direction, a verified image link, error ≤5 m, a shifted observation and silence on the matched control. Responses within six seconds are a stricter subset. Paired uncertainty retains all variants, signs and clips in ten blocks of twelve timing seeds. It describes these simulated timing draws and cannot measure field reliability.

## Local reproduction

Use the original Return cache for discovery and a fresh destination for the independent test. To inspect the two new experimental screens, see the [local keyed comparison](RETURN.md#try-the-local-comparison). In a rescue event the route field identifies the winning branch.

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.cycle_trials "$r/Cadence836" "$d/Cycle" --until $until
python -m airwatch.cycle_results "$d" "$d/Cycle/Metrics"
python -m unittest airwatch.test_cycle airwatch.test_return
```

The independent checkpoints took about 5 minutes 19 seconds of elapsed wall time to generate with concurrent workloads.
