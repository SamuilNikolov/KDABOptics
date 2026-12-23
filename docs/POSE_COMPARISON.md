# Comparing aircraft attitude, height and range on matched Diamond recordings

**What can the camera support?** A position report can be inconsistent with the image even if the aircraft type is unknown. Attitude and span-based distance require additional visual information. This development experiment compares two estimates of a discrepancy, measures when each has enough history, and tests how often a clean comparison would have responded anyway.

Heading, pitch and roll here are **external simulator fields**. The experiment does not assume they arrive with standard ADS-B position reports. Ground track is a different quantity. The [velocity comparison](TRANSVERSE_VELOCITY.md) handles track and climb separately.

## Matched input

Reuse the native heavy-rain [camera comparison](metrics/native_pair_811/paired.csv) and [pose measurements](metrics/native_pose_811/accuracy.csv). The four underlying passages are DA42 and DA62 on departure and landing. Each has a stock appearance, a separate stock repeat and three body-paint variations, two native resolutions (1280×720 and 1920×1080) and two image-analysis methods (`rank` and `guarded`). The scene uses proxy models. The background, weather, camera origin, viewing direction and exposure sequence are held fixed for these comparisons. Both outputs use the same underlying 1024-pixel cube setting. Higher output resolution alone does not guarantee more independent scene detail.

The [input cache](../airwatch/native_inputs.py) verifies the recorded sources and output receipts, keeps the first 480 exposures per stream at 30 Hz and checks the timestamps across all 20 variants of each passage. All visual observations remain available for association, including competing objects. The two algorithms reuse each camera capture. Twelve repeats change the report noise and sign without changing the images. The full data set has **four trajectories**, with 80 analysis outputs and 960 replay blocks. Do not count these as 960 independent flights.

## What changes in each trial

Use a jittered 5 Hz packet schedule. The first seven seconds establish history and the next nine contain a persistent change to one quantity. The direction alternates by seed. The unchanged counterpart shares the same noise, optical stream and packet times. For each passage and seed, all paint, resolution and analyzer settings get the same report draw.

The simulated position error has 3 m standard deviation per axis and 0.9 correlation over 200 ms. The extra attitude channels use 0.25° standard deviation independent angular noise. Magnitudes and thresholds are development choices, without measured field calibration.

| Field | Change magnitudes | Alert thresholds | Signed measurement |
|---|---|---|---|
| Heading | 5°, 10°, 20° | 5°, 10° | Reported body heading minus optical heading |
| Pitch | 3°, 6°, 10° | 3°, 5° | Reported pitch minus optical pitch |
| Roll | 2°, 5°, 10° | 2°, 5° | Reported roll minus optical roll |
| Height | 5, 10, 25 m | 5, 10 m | Reported ellipsoid height minus visual ellipsoid height |
| Range | 50, 100, 150 m | 50, 100 m | Reported slant distance minus estimated wingspan range |

For height, shift the reported position along the local up axis, then transform to WGS84. Use the nominal local up shift as the reference for the ellipsoid height change. This is a local approximation. Never compare pressure altitude directly to this quantity. For range, shift along the **instantaneous** sightline. This leaves ideal bearing unchanged. The range check depends on apparent size and the assumed span of the visually estimated aircraft type. A wrong type, oblique view or unreliable silhouette can bias both height and range. Only the unaided frontal-span method qualifies.

Angles use the shortest signed difference in [−180°, 180°). A median across the wrap boundary uses a common local arc. Withhold it when the samples cannot be placed within the chosen half circle. No reported type or attitude chooses the image track. Changes to position can still affect the geometric association.

## Two comparison rules

The [history estimator](../airwatch/pose_evidence.py) runs on unique packets for an established visual link. A missing observation clears the affected history, as does a gap beyond 1.5 nominal report intervals or a change of link. Missing attitude need not invalidate a usable range comparison.

- **Level** takes the signed median of the latest five measured residuals. It can detect a continuing offset, including a pre-existing one, but may retain a camera bias.
- **Change** subtracts the signed median of the preceding ten residuals from that five-report median. It can suppress persistent bias. It requires a longer uninterrupted history and gradually loses a continuing discrepancy as the earlier window fills with altered packets.

Both rules compare the absolute value with the selected threshold. The first crossing after onset is assessed without retrying a better one. The detector receives no intervention time. The evaluator checks the contributing packet observations against the archived geometric associations. These reference labels are not manual visibility annotations.

## Reading the tables

Each overall arm has 240 windows from four passages, five paint/repeat variants and twelve report draws. The controls expose the same windows at zero change. Keep the denominators separate for unavailable comparisons, early alerts, any post-change alerts, verified alerts and changes that are correctly timed.

The `paired` count requires the unchanged control to be silent **and** to have a verified comparison at the actual first response packet. The changed arm must have verified support throughout that first vote. For the change rule the supporting interval must also contain the intervention. The `correct_sign` count additionally checks direction. `within_quarter` requires a first-response error within 25% of the nominal injection. `first_s` and `first_error` percentiles include paired detections only. They can include samples from before onset.

The separate `error` and `signed_estimate` columns assess estimation independently of alerting. The level rule uses the median of complete, verified, post-change windows. The change rule uses the single known boundary where all ten earlier packets precede onset and the next five follow it. This second measure is an evaluator diagnostic. It is unavailable to an online observer without knowing the onset. The estimate's sign is oriented by the injected direction for aggregation. Error uses the absolute discrepancy before aggregation.

In paired comparisons, A and B follow the order in the comparison name. For positive trials a success means a correctly signed paired detection. For controls it means an early or later alert, an undesirable outcome. The four counts partition the pairs into A only, B only, both and neither. The shared subset requires quiet controls and usable registered comparisons on both sides. This subset is informative for positive trials only. `error_b_minus_a` uses pairs with an available estimate on both sides. Negative values favor B for this metric.

## Measured development results

The [summary](metrics/pose_843/summary.csv) includes 76,800 comparisons. This selection uses the guarded analyzer, 1920×1080 output, the five-packet level rule and the higher of each field's two thresholds. Counts are out of 240 replays per row. The controls have no injected change. The final column measures error over complete verified post-change windows regardless of alerting. First-response accuracy is a separate question.

| Change | Threshold | Controls responding after onset | Paired, correct direction | First estimate within 25% | Median error |
|---|---:|---:|---:|---:|---:|
| Heading 10° | 10° | 0 | 235 | 234 | 0.59° |
| Pitch 6° | 5° | 0 | 240 | 234 | 1.13° |
| Roll 5° | 5° | 0 | 200 | 196 | 0.41° |
| Height 10 m | 10 m | 0 | 214 | 172 | 1.94 m |
| Range 100 m | 100 m | 99 | 108 | 64 | 45.84 m |

**Range remains unreliable.** At 100 m the level rule also triggered on 35 controls before onset. The change rule reduced the post-onset control count from 99 to 18 and produced 103 correctly signed paired responses. Its 27.02 m median error used 185 known-boundary estimates, while the level rule had 240 estimates. An online system does not know that boundary. Neither rule establishes independent ground truth for a radial discrepancy.

Height is sensitive to the chosen threshold. Lowering the level threshold from 10 m to 5 m produced 136 post-onset control responses. With the 10 m threshold, a 25 m height change yielded 240 correctly signed paired responses and 235 first estimates within 25%. At 5 m of injected change, 80 paired responses crossed that same threshold, with **none** within 25%. Crossing a threshold can select the largest noise excursions when the actual change is small.

### Effect of resolution

In the [paired resolution table](metrics/pose_843/paired.csv), the guarded level comparison of a 100 m radial change gave six correctly signed paired responses at both resolutions, another 102 at Full HD alone and none at 720p alone. Across 228 common range estimates, the median difference in absolute error favored Full HD by 36.77 m. For the 10 m height change the median improvement was 0.20 m. For 5° roll it was a 0.06° increase in error, with 13 successes only at 720p and nine only at Full HD. Higher resolution helped some measurements more than others on these four simulated passes.

## Abrupt changes in slant range

Range850 reuses the same four passes, paint treatments, report draws and optical inputs. The aim is to reduce errors from persistent optical size bias. This requires a stable track on both sides of a change. It cannot establish that an offset already present at acquisition is wrong.

At 5 Hz, compare reported distance minus apparent-span distance before and after every candidate packet. Use three, five or eight reports on each side. Compare separate medians, a shared linear slope with two intercepts, and a median within-side slope with median intercepts. Missing span, changed visual type, a broken link or a large gap prevents a measurement. The size rule requires at least 25 m of change and at least three robust scatter scales. A second rule also requires a timing-guarded trajectory peak at this packet. The projected peak must reach 25 m, have the same sign and agree to within the larger of 15 m or 35% of the projected peak. Both measures use the same reported positions. Agreement cannot establish independent optical depth.

Evaluate unchanged, delayed by 200 ms, shifted laterally by 25 m and shifted radially by 25, 50, 100 or 150 m. All shifts begin at 7 s. Keep the first response after onset, including a response pointing at the wrong boundary. Credit a paired hit only when that response identifies the first changed packet, all its span observations belong to the target, and the matched unchanged control is quiet and has a verified estimate at the same boundary. The detector receives neither the change time nor reference IDs. The separate known-boundary error uses reference timing and includes available estimates below threshold. It measures estimation quality under ideal localization.

### Results for abrupt radial shifts

The [120,960 comparisons](metrics/range_850/summary.csv) reuse four synthetic flights. The table uses the guarded image analysis, three reports on each side, a shared linear trend and the joint rule. Every row has 240 opportunities. The last column measures absolute error in the span residual change among paired responses.

| Radial shift | Paired at 720p | Paired at 1080p | Within 25% at 1080p | Median error at 1080p |
|---|---:|---:|---:|---:|
| 25 m | 35 | 45 | 22 | 6.32 m |
| 50 m | 119 | 155 | 119 | 8.57 m |
| 100 m | 142 | 189 | 177 | 10.17 m |
| 150 m | 155 | 189 | 189 | 10.17 m |

The joint rule produced no post-onset responses on unchanged, delayed or lateral-only controls at either resolution for this configuration. Every paired response had the correct sign. Median delay was 0.67 s. At 1080p the known-boundary estimate was available in 189 cases. In 46 of the 51 remaining cases the visual type was unstable. The 100 m step illustrates the cost of relying on span alone. Only 104 unchanged controls stayed quiet throughout and only 69 changes earned paired credit without the trajectory check.

For the 100 m step at 1080p, changing the guarded trend window to five reports per side reduced paired responses from 189 to 153. With eight per side the count fell to 90. The rank analyzer with three per side yielded 204, including 203 within 25% and a median error of 5.64 m. Stable type assignments matter even when measuring a change rather than an absolute range.

The projected trajectory peak alone had a median error of 0.87 m on the 189 guarded 1080p paired responses for 100 m. This accurate number comes from the simulated report discontinuity. Both estimates depend on the report. Agreement with span adds a consistency check but cannot verify absolute depth. A gradual radial drift or an offset present from first sight may leave no such peak.

## Local replay

Use the original verified NativePair811 material and a fresh cache path. Both cached inputs and per-block outputs stay local.

```powershell
$r = "Results/Recognition/weather"
python -m airwatch.native_inputs "$r/NativePair811" "$r/NativeInputs843"
$until = (Get-Date).ToUniversalTime().AddHours(2).ToString("o")
python -m airwatch.pose_campaign "$r/NativeInputs843" "$r/Pose843" --until $until --repeats 12
python -m airwatch.pose_report "$r/NativeInputs843" "$r/Pose843"
```

The report prints completed repeats. Add `--publish <new-directory>` after all blocks finish to export both tables and the experiment manifest.

Run the radial comparison separately with the same cache.

```powershell
python -m airwatch.range_campaign "$r/NativeInputs843" "$r/Range850" --until $until --repeats 12
python -m airwatch.range_report "$r/NativeInputs843" "$r/Range850" --publish "$r/Range850Tables"
python -m airwatch.check_range
```
