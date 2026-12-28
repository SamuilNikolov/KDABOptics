# When a late report looks displaced

**A timing range can prevent false alerts by leaving a comparison unresolved.** In a daylight jet departure with new report delay, treating the time as known flagged 227 of 245 unshifted histories. Allowing any extra delay up to 800 ms eliminated those alerts but left all 245 unresolved. A simulated independent age measurement accurate to ±50 ms cleared 237, left eight unresolved and produced no false alerts. That timing measurement is hypothetical.

[Timing table](metrics/age_interval.csv) · [Type veto table](metrics/pair_labels.csv) · [Original paired captures](PIXEL_PAIR.md) · [Earlier analytical timing study](AGE_BUDGET.md)

## Six new departure pairs

We froze the image tracker, baseline and guarded motion fits from the [previous replay](PIXEL_PAIR.md). A new 16 s A320neo takeoff segment uses 7° and 10° horizontal fields of view at 1280 × 720. Camera A stays at the modeled roof. Camera B sits 250 m across the runway axis. After seeing the tower and antenna masts, we repeated the segment with B 60 m higher, changing pitch from −0.15° to −1.95°. The raised layout is a development choice. No physical mounting location is assumed.

This adds six pairs of offscreen Unreal renders to the original eight. They reuse the aircraft, terrain, flight circuits and weather recipes. Each eye is rendered and tracked separately. The geometry never sees aircraft truth or reports. New synthetic report draws are shared between layouts. The new segment tests generalization across motion. No claim is made about unseen airports, lateral drift or real weather.

| Departure | Unique B / primary A | Ambiguous | Baseline solved / 131 | Along MAE | Guard solved / 131 | Fresh baseline false alerts / scored |
|---|---:|---:|---:|---:|---:|---:|
| Low, daylight | 425 / 472 | 8 | 131 | 14.00 m | 35 | 51 / 243 |
| Low, cold front | 120 / 471 | 1 | 0 | — | 0 | — |
| Low, backlight | 134 / 416 | 0 | 0 | — | 2 | — |
| Elevated, daylight | 466 / 472 | 1 | 131 | 5.77 m | 131 | 0 / 245 |
| Elevated, cold front | 471 / 472 | 0 | 131 | 6.59 m | 131 | 0 / 245 |
| Elevated, backlight | 415 / 416 | 0 | 125 | 7.11 m | 126 | 42 / 234 |

Unique and ambiguous counts describe the candidate search used by the guarded fit. The baseline selects each eye's most frequent early track independently. The remaining primary slots have no compatible B candidate. Each layout has 131 overlapping estimates from one path. Baseline along MAE uses solved samples only. Zero scored comparisons means no evidence about false alerts. Among elevated passes, daylight and cold front stayed under a descriptive 5% false-control budget in the fresh condition. Backlight exceeded it for both methods. A real alert rule would also need to meet the budget with stale reports and adequate coverage.

## Timing sensitivity

The [trial code](../airwatch/age_trials.py) uses the same 1 Hz opportunities, 15% packet loss, correlated position noise, clock offset and comparison windows as the earlier replay. Each layout has 256 scheduled histories with identical unsigned controls and counterfactual ±40 m late shifts. The new delay is zero during calibration, then uniformly 150–800 ms in the late window. When plotted or counted here, positive means report ahead. The real-landing analysis uses the opposite subtraction.

After the early clock fit, add optical forward speed times the candidate extra report age to each late residual. Because forward speeds are positive, the lower and upper median endpoints occur at the two age bounds. This approximation assumes locally constant velocity. An interval covers only the specified timing change. Camera noise, timing jitter, acceleration, clock-fit error and report noise can still push the true displacement outside it.

- Flag ahead only if the entire interval is at least +20 m. Flag behind only if the entire interval is at most −20 m.
- Clear only if the entire interval is strictly between the thresholds. A straddling result is unresolved. Fewer than three usable observations in either window gives no score.
- The point rule assumes no new age. Unknown allows 0–800 ms. Either direction allows −800 to +800 ms as a conservative stress. The two auxiliary modes simulate a separate measurement of the age change with one bounded uniform error per history, shared across the late window. Intersect the resulting range with 0–800 ms. An API arrival time alone does not supply that measurement.

Elevated daylight jet departure, baseline fit, hidden new age. Of 256 histories per sign, 245 scored. Signed hits require the correct direction and a clean association audit. The last column counts histories whose entire displacement interval was within 10 m of the injected amount. Both shift signs translate the same interval.

| Assumption | False alerts | Cleared | Unresolved | +40 m hits | −40 m hits | Entirely within 10 m |
|---|---:|---:|---:|---:|---:|---:|
| No correction | 227 | 18 | 0 | 18 | 245 | 1 |
| Unknown extra age | 0 | 0 | 245 | 18 | 145 | 0 |
| Either direction | 0 | 0 | 245 | 0 | 145 | 0 |
| Auxiliary ±200 ms | 0 | 97 | 148 | 110 | 232 | 12 |
| Auxiliary ±50 ms | 0 | 237 | 8 | 237 | 245 | 110 |

Even ±50 ms left 15 false alerts in 234 scored backlit controls with hidden age. In the fresh backlit scenario it left 42 of 234. The sharp performance change with illumination is a reason to record camera quality and abstentions during a field pilot. These sensitivity results cannot establish interference.

## Can geometry veto a wrong type?

Camera B in the elevated cold front sometimes called the jet a Diamond. We tested a size veto after seeing the error. For a uniquely paired slot, convert each measured box width into transverse extent using that camera's focal length and the triangulated distance. Withhold a label only if both estimates exceed 125% of its nominal span. Never guess a replacement. The strict comparator uses the existing [two-sided span check](../airwatch/geometry.py) on the mean. A foreshortened or partly hidden object can look much narrower than its true span.

| All 14 pairs, both cameras | Correct labels | Incorrect or suspect | Withheld |
|---|---:|---:|---:|
| Raw | 5,302 | 758 | 3,720 |
| Upper limit only | 5,277 | 398 | 4,105 |
| Strict | 4,913 | 393 | 4,474 |

Only 9,780 of 13,440 planned camera slots had a unique pair. A label gets credit only with the correct type and both anchors near the projected target. Frames are strongly correlated. On the elevated cold-front jet the upper limit suppressed all 228 wrong labels from B in paired slots, leaving B silent. It removed none of the 42 DA62-to-DA42 errors in the three light-twin passes. Both jets share the same nominal span here. No production label policy changed.

## Reproduce

Use the [capture instructions](PIXEL_PAIR.md#reproduce) with shots `departure` and `elevated`, each under `high-noon`, `cold-front` and `backlight`. Run from the project root with the existing local dependencies. Supply all 14 directories after the CSV name to regenerate the full aggregates. The example below runs one pair.

```
python -B -m airwatch.age_trials Results/ages.csv Results/PixelPair/pair/elevated_high-noon_1
python -B airwatch/check_age_interval.py Results/ages.csv
python -B -m airwatch.pair_labels Results/labels.csv Results/PixelPair/pair/elevated_high-noon_1
python -B -m unittest airwatch.test_age_interval airwatch.test_pair_labels airwatch.test_pixel_pair
```

The timing CSV repeats optical counts across ten treatments per method. Avoid summing identical exposures. `covers_shift` counts intervals containing the exact shift. A point estimate almost never passes that equality test. Use `all_within_10m` to compare practical tolerance and `midpoint_within_10m` for the less restrictive midpoint score.
