# Do the Diamond attitude results hold across other rain scenes?

The [first study](POSE_COMPARISON.md) measured four Diamond passages in heavy rain. This follow-up reuses 24 previously analyzed synthetic recordings. It includes the C172P, DA42, DA62, A320neo and B739 on departure and landing in light rain and squall, plus four Diamond heavy-rain recordings. Changes in recognition, visibility, motion and scene content can all affect these results. The recordings do not isolate the causal effect of rain.

## What changes

Each 16-second clip has 12 report draws. For an aircraft and phase, the same draw supplies the scheduled 5 Hz jittered reports, 3 m per-coordinate position noise with 0.9 correlation at 200 ms and independent 0.25° body-angle noise in each weather condition. The actual clip clocks and image measurements are retained. Sign alternates by draw. For each draw the four simulated report backgrounds are as follows.

1. Nominal measurement noise throughout.
2. A 200 ms increase in state age at seven seconds, applied to the positions and the three body angles.
3. A 25 m shift to the camera right or left at seven seconds.
4. A 25 m change in local vertical position at seven seconds.

On top of each background, apply no angle error or a persistent change to **one** reported body angle at seven seconds. Use the same magnitudes as Pose843. Heading changes by 5°, 10° or 20°, pitch by 3°, 6° or 10°, and roll by 2°, 5° or 10°. Use the same sign as the paired spatial change. These are simulator metadata, separate from ground track, vertical speed and standard position reports. The unchanged angle control on a displaced background still contains that displacement.

## Comparison and scoring

Do not supply body angles, aircraft type or evaluator labels to the geometric association. Use the first camera exposure at or after each packet, and retain all competing optical objects. Geometrically competing links cannot provide a measurement. An established link can use historical evidence. Pose estimates compare the supplied body angle with the corresponding visual estimate. Use the same circular medians, two thresholds and level and change rules as the [receiver](POSE_STREAM.md). Missing measurements break history. Evaluate the first crossing, even if unverified, early, misdirected or followed by a better one.

The comparison clock is exposure availability. Network and image processing latency are additional. Attribute a window only if every contributing optical sample matches the simulated aircraft under the existing geometric audit. A change estimate must straddle the intervention. A signed success also requires a quiet matched control with verified support at that precise packet. Require first response within two seconds and error no larger than a quarter of the injected angle for prompt accuracy. Retain all 288 clip and draw pairs in the overall denominator for each combination. Record paired gains and losses against nominal conditions. A control response indicates a false comparison of body angles relative to that background.

Use separate breakdowns by weather, phase, aircraft and the common Diamond subset in each weather condition. Each heavy subset includes only 48 repetitions of four passages. The full set of 55,296 comparisons includes 24 recordings, many related conditions and overlapping windows. These are descriptive development results. Do not infer separate independent flights or heading capability from a position-only source.

## Reproducing the comparisons

Use the verified Cadence836 local recording cache. Choose fresh output folders. The archive check reads the committed tables without requiring the original footage.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddMinutes(15).ToString("o")
python -m unittest airwatch.test_pose_stream airwatch.test_attitude_weather
python -m airwatch.attitude_weather "$r/Cadence836" "$r/Attitude919" --until $until
python -m airwatch.attitude_report "$r/Cadence836" "$r/Attitude919" --publish "$r/Attitude919Tables"
python -m airwatch.check_attitude
```

For speed the three independent angle channels are processed together. Each channel sees only its own reported and observed angle. The tests compare the measurements, supporting times and availability to the arrival receiver. The campaign records exposure time, while the online receiver also records arrival decisions.
