# When timing metadata is incomplete

The [follow-up clock tests](AGE_PROVENANCE.md) extend this experiment to delays during calibration, invalid zeros, resets and disagreement between two timestamps. The new offline examples accept an explicit position key and clock generation.

## KD-371 protocol

Freeze the moving-target selector from [the acquisition study](ACQUISITION.md), compare all six original pairs, then replay the 23 earlier pairs separately. All are existing development recordings. Each scene contributes 256 scheduled histories per sign. Use the original report draws for the same subject, identical across treatments. Keep the original clock fit, 1 Hz epochs, 15% independent loss, 20 m alert threshold, 40 m displacement starting after calibration and 10 m accuracy target. Measurements have the same sign as in the acquisition study, positive when the report is ahead of the camera.

Compare zero new age, fixed age across the five late samples, independent 0–800 ms jitter, one two-sample burst and a linear ramp from zero to 800 ms. Repeat jitter with half the metadata missing, one corrupted sample, a common 300 ms underestimate, a common 300 ms overestimate and a reset to zero. Each metadata value is a **hypothetical** estimate of additional position age. Add independent ±50 ms uniform error and clip readings to the assumed 0–800 ms range. Missing metadata never means zero.

Keep point and timing-range median comparators. Test an alternative constraint that a **constant** displacement must satisfy all but at most one late sample, with an 8 m allowance on each side for non-timing residual error. Compare both methods with and without the metadata, plus a wider median correction assuming ±350 ms. The extra 300 ms in the last method matches the bias test by construction. These are assumptions for a stress test. No parameter is fitted to the evaluation results.

Report eligible versus scheduled, conflicting evidence versus unresolved, control alerts, shifts incorrectly cleared, signed detections and interval width. Preserve identity-audit failures. Do not give credit for an accidental hit on the wrong aircraft. This is an offline test of evidence from the late window. No change to the live tower.

## Findings

**Position age matters more than the number of timestamps.** In the six replay pairs, a timing channel missing half its values still helped resolve 1,124 unshifted comparisons under changing delay. A channel that reset every value to near zero generated 262 false alerts on the same 1,336 eligible histories. The channel is simulated. A receiver's local arrival time cannot provide this information on its own.

The [main table](metrics/timing_hints.csv) has 29 replays × 10 timing cases × 6 methods. There are 1,536 histories per sign on the six recent replays, of which 1,336 were eligible. Of 5,888 scheduled on the 23 earlier replays, 3,517 were eligible. Seven earlier replays contributed zero eligible comparisons. These counts include the costs of initial selection, optical support, report loss and the requirement of at least three usable observations in **each** window. Eligibility never changes with the timing treatment. No eligible history failed the projected anchor audit. A correct association under that proxy can still have large optical range errors. These are repeated paths with shared random draws, not independent flights.

### Six recent pairs

All rows below use 1,336 eligible controls and 1,336 eligible shifts in **each** direction. A hit requires the entire interval beyond the 20 m threshold in the injected direction. An unresolved control crosses a decision boundary. The overlap rule can also produce contradictory evidence, shown separately. Shifted clear counts combine both directions, with 2,672 eligible shifted cases.

| Delay and method | Control alerts | Clear | Unresolved | Conflict | +40 m hits | −40 m hits | Shifted clear |
|---|---:|---:|---:|---:|---:|---:|---:|
| Jitter, ignore age | 347 | 989 | 0 | 0 | 989 | 1,336 | 347 |
| Jitter, 0–800 ms range | 0 | 709 | 627 | 0 | 989 | 943 | 0 |
| Jitter, range overlap | 0 | 335 | 1,001 | 0 | 759 | 688 | 0 |
| Jitter, ±50 ms readings | 0 | 1,334 | 2 | 0 | 1,336 | 1,334 | 0 |
| Half missing, ±50 ms | 0 | 1,124 | 212 | 0 | 1,240 | 1,213 | 0 |
| One inverted reading, ±50 ms | 0 | 1,334 | 2 | 0 | 1,336 | 1,334 | 0 |
| 300 ms low, ±50 ms | 28 | 1,196 | 112 | 0 | 1,196 | 1,336 | 28 |
| 300 ms high, ±50 ms | 67 | 1,164 | 105 | 0 | 1,336 | 1,164 | 67 |
| Reset, ±50 ms | 262 | 989 | 85 | 0 | 989 | 1,336 | 262 |
| Reset, ±50 ms overlap | 117 | 706 | 357 | 156 | 707 | 1,179 | 117 |
| Reset, ±350 ms | 14 | 978 | 344 | 0 | 989 | 1,325 | 14 |

Under jitter, the ±50 ms median placed the full interval within 10 m of the injected shift on 1,185 of 1,336 eligible cases per sign. Only 404 intervals contained the exact shift. This distinction matters because these intervals describe what the assumed timing variation can do. They omit uncertainty in the clock fit, the camera anchor and the noisy positions. They are unsuitable as confidence intervals.

### Earlier replays and a follow-up guard

The same ±50 ms comparator generated **24 alerts under correctly bounded jitter** on the earlier views. It generated 631 alerts with a 300 ms underestimate and 299 with a 300 ms overestimate. Even when the timing channel met the assumed bound, performance depended on the camera path. On fresh reports without correction, 40 of the 74 false alerts came from the elevated backlit departure. The earlier recordings include waits for a clear line of sight, illumination changes and takeoffs. No independent field claim follows.

After inspecting the reset failures, we tested a [follow-up](metrics/timing_guard.csv) that gives each reading at or below 50 ms the entire 0–800 ms range. For the rest it assumes ±350 ms. A reset and a genuinely fresh packet can give the same reading. We added three cases to test this tradeoff. The first resets all readings under constant delay. The second independently resets 30% of readings under jitter. The third reports 350 ms under jitter. All still receive ±50 ms reading noise.

| Earlier views, 3,517 eligible per sign | Control alerts | Clear | Unresolved | +40 m hits | −40 m hits |
|---|---:|---:|---:|---:|---:|
| Constant delay and reset, ±50 ms | 1,617 | 1,578 | 322 | 1,578 | 3,517 |
| Constant delay and reset, ±350 ms | 458 | 1,512 | 1,547 | 1,578 | 3,451 |
| Constant delay and reset, guard | 3 | 875 | 2,639 | 1,578 | 2,322 |
| 30% reset, ±50 ms | 96 | 3,257 | 164 | 3,296 | 3,478 |
| 30% reset, guard | 0 | 1,950 | 1,567 | 2,503 | 2,696 |
| Fresh, ±50 ms | 52 | 3,342 | 123 | 3,483 | 3,376 |
| Fresh, guard | 40 | 10 | 3,467 | 3,483 | 10 |

The guard suppressed most reset errors by withholding decisions. On fresh streams it lost almost all ability to detect a report behind the optical estimate. We did **not** adopt it. A field recorder should distinguish a missing, invalid or uninitialized position timestamp from a verified recent one and preserve the original samples for replay.

## Implementation details

The [estimator](../airwatch/timing_hints.py) uses report minus optical station after the frozen early offset fit. It adds the product of forward optical speed and candidate additional report age at each late epoch. For the median rule, positive speeds make the two endpoint medians the extrema. For overlap, expand every individual interval by 8 m in each direction and omit one usable report at a time. Take the smallest interval covering all nonempty intersections. This retains incompatible alternatives conservatively. If none intersect, the result is a conflict. A missing comparison has insufficient optical or report support. It is never a conflict, clear or alert.

The [replay](../airwatch/timing_hint_trials.py) randomizes a shared synthetic late-window pattern for each history index. The first five reports calibrate timing. The five later positions come from the simulated trajectory at the report epoch minus the scenario's extra delay. The two-sample burst starts uniformly in the first four late slots. The inverted sample replaces one randomly chosen age with 800 ms minus that age. Calibration never sees the injected ±40 m shift. The same scalar shift at all late epochs translates the final interval endpoints exactly. No weather or aircraft labels enter the correction.

## Reproduction

The standalone audit needs only Python and the public tables. To regenerate both CSVs, use the 29 extracted camera pairs from [initial captures](PIXEL_PAIR.md), [departures](AGE_INTERVAL.md), [type transfer](TWIN_TRANSFER.md) and [acquisition](ACQUISITION.md). Keep the same optical profile and take 1. The replay takes the directory list explicitly.

```powershell
python -B airwatch/check_timing_hints.py
python -B -m unittest airwatch.test_timing_hints
$pairs = Get-ChildItem Results/PixelPair/pair -Directory -Filter '*_1' |
  Sort-Object Name | Select-Object -ExpandProperty FullName
python -B -m airwatch.timing_hint_trials Results/timing.csv @pairs
python -B -m airwatch.timing_hint_trials --followup Results/guard.csv @pairs
```
