# What one MicaPlex camera can check

Start with the [receiver timing results](EPOCH_RESULTS.md) for 1 Hz along-track checks, long controls and a replay of hidden delay cancelling an imposed displacement.

**A change across the camera view is measurable. A large error along the viewing direction can remain invisible.** These experiments use synthetic observations with deliberately altered reports. There are no real aircraft measurements in the results.

For the rooftop baseline, start with the [1 Hz comparison and freshness benchmark](FRESHNESS_RESULTS.md). It separates time in transit from uncertainty in the original position time and measures the cost of each.

The [1 Hz direction and displacement study](SPARSE_RESULTS.md) shows which timing fields to record, how to reproduce an ambiguous along-track shift and when the camera can support the reported direction.

## Reproduce two comparisons

Use the [Airwatch environment](RECOGNITION.md) from the repository root. These examples contain optical observations and decoded reports. They need no renderer, live feed, model weights or private recordings.

```sh
python -m airwatch.track_brief --id S04 --events docs/examples/synthetic_tracks/squall.jsonl
python -m airwatch.track_brief --id A --events docs/examples/synthetic_tracks/heavy.jsonl
```

* **A320neo in a squall.** At 4 s the report shifts 25 m north and 10 m up. At 5.26 s the first [motion fit](MOTION_STREAM.md) reports **+24.97 m right and +10.39 m up** in the camera plane. Those axes differ from geographic north and vertical. The link depends on earlier observations. If the relative age changed by up to ±250 ms, the fitted magnitude would span 25.62 to 28.49 m from that effect alone. This sensitivity range excludes other sources of uncertainty.
* **DA42 in heavy rain.** At 7 s the reported range increases by 150 m along the sightline and along-travel speed increases by 10 m/s. The position comparison stays quiet on all 70 measurable packets. Velocity decisions disagree between two distance estimates on 30 of 68 comparisons. In the [runway replay](RUNWAY_STREAM.md), a ±10 m constraint around the centerline yields a first range interval of +39 to +318 m at 7.72 s. A ±25 m constraint leaves the sign unresolved. [A wrong runway assumption](RUNWAY_RESULTS.md) can generate a discrepancy even on a perfect report.
* **737-900 in light rain.** The [separate film and timeline](BODY_REPLAY.md) show a 25 m rightward change and altered supplemental attitude. The first fitted vector was +26.49 m right and +2.71 m up at 1.10 s after onset including the 250 ms receiver hold. Six contested packets at the end have no assigned comparison. This is a selected example.

Add `--json` for packet counts, availability, the first indication with its original times and the age sensitivity. The brief reads one target at 5 Hz, reports once at end of input and does not advance the receiver clock artificially. Reports still held at the end are listed separately. For individual decisions use `python -m airwatch.receiver --motion-fit --pose --id S04 --events docs/examples/synthetic_tracks/squall.jsonl`. The [earlier replay check](REPLAY_CHECK.md) verifies different estimators on the same inputs.

## How large a discrepancy is detectable?

![Measured response levels on analytical stations](metrics/response_913.png)

The [locked comparison](CONFIRM_RESULTS.md) used 3,220 new analytical stations with an existing track. Correct direction means a positive dot product with the observable displacement. Accurate means that the first indication also arrived by two seconds of camera exposure time with at most 5 m transverse error. Both require clean history and a quiet matched control. The simulated reference enters the evaluator after the receiver makes its decision.

| Question | Measurement | Interpretation |
|---|---|---|
| Does a 25 m shift stand out? | With nominal noise and no extra delay the selected gate was accurate on 1,275/1,600 lateral circuit shifts and 1,267/1,620 lateral turning passes. | Across four 25 m directions, nine noise settings and two ages, accuracy dropped to 74,823/231,840 (32.3%). These are repeated comparisons. |
| Is a bigger change enough? | At 50 m lateral or vertical, all 72 grids supported at least 90% timely correct directions. Only seven grids supported 90% accurate vectors at any tested size through 100 m. | [Detection and quantification](RESPONSE_LEVELS.md) need separate scores. The stricter gate lost sensitivity at 10 and 15 m. |
| What about false alarms? | On 4,500 unchanged analytical circuits, the selected rule produced 56 starts against 182 for Angle60. The worst pooled profile saw 19 starts in 62 scheduled hours. | The 15 profiles share simulations. These rates cannot be applied to rooftop footage. |
| Can timing dominate? | At ≥50 m/s across the view, adding 200 ms of state age dropped accurate 25 m estimates from 2,026 to 67 in 8,460 paired trials. | [Transverse speed](GEOMETRY_TIMING.md) matters. [Independent timing measurements](LAG_RESULTS.md) are essential before correcting a displacement. |

These numbers describe the locked gate with its original estimate. The [optional motion fit](MOTION_FIT_RESULTS.md) revises a released vector. It does not trigger additional releases. Simulated bearings omit missed detections, occlusion and identification errors.

## What the camera adds and where it fails

* **Aircraft type.** On [20 reserved simulation clips](WEATHER_RESEARCH.md), the guarded model got 10,166 of 10,681 primary frame opportunities right. All 73 wrong answers were B739 classified as A320neo in one squall landing. Other aircraft in the same images fared much worse. There is one mesh per type. A type does not identify an individual aircraft.
* **Association.** A unique match is still an estimate. Keep [history-only links](HISTORICAL_PAIR.md) provisional. When the link is missing or contested, the receiver can abstain. A [comparison against all bearings](SIGHT_RESULTS.md) can constrain a discrepancy under explicit allowances without identifying the target.
* **Altitude.** A 10 m vertical change yielded 195 paired successes in 288 [six-second replays](ELEVATION.md) assuming up to 50 m horizontal error. With an actual 500 m ground error and no height change, the same assumption produced 108 false signs in 212 verified windows. Use a common ellipsoid reference. The image-plane up component alone is insufficient.
* **Speed and orientation.** [Angular rates](TRANSVERSE_VELOCITY.md) depend on range. Use the velocity comparison only with stated scale assumptions. [Body heading, pitch and roll](POSE_STREAM.md) require external comparison fields. Ground track cannot replace body heading. Overlapping windows reuse measurements.
* **Missing reports.** The [source monitor](SOURCE_HEALTH.md) distinguishes no position fix, silence, stale traffic and camera outages. None of these states establishes jamming. A spatial mismatch alone cannot establish spoofing or distinguish its cause from a clock, calibration or association error.

## Next evidence needed

Use [independent exposure marks](EXPOSURE_CLOCK.md) to measure the camera timebase. A [paired timing study](AGE_BUDGET.md) found that the same event can pass at one end of a timing interval and fail at the other. [Interpolating camera directions](EXPOSURE_PAIR.md) increased the 95th percentile optical error on the recorded simulation. Comparison at the next exposure can partly cancel an existing optical error. Keep exposure-time and report-time errors separate.

The [phone pilot](PHONE_PILOT.md) can start with optics and synchronization checks. Log original exposures, state times and arrival times separately. Check alignment against independent landmarks and record unchanged traffic first. Measure misses and abstentions at the flight level before interpreting altered copies of recorded reports. For independent depth, prioritize a [second surveyed optical station](PAIRED_BEARINGS.md) with useful angular separation and an independent position reference for evaluation.

Run `python -m airwatch.check_confirmation`, `python -m airwatch.response_levels` and `python -m airwatch.geometry_timing` to audit the analytical tables. The simulations do not validate an operational alert threshold.
