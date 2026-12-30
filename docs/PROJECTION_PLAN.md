# Protocol for the single-camera integrity experiment

## Question

When a 1 Hz aircraft report is displaced, how often does its projected position disagree with the aircraft location measured by a calibrated camera? How much does that answer change with motion direction, unreported age and optical coverage?

The primary quantity is the fraction of all scheduled four-report windows that produce a warning. Report the fraction usable and the warning fraction among usable windows beside it. At zero injection the corresponding warnings are false alarms under this simulation. Unsupported comparisons are neither clean observations nor detections. No part of this test diagnoses the cause of an inconsistency.

This protocol precedes the new image-plane replay. The team has already analyzed these same development recordings for stereo accuracy, timing and weather. It is not a prospective evaluation on unseen flights. Any departures from the plan should be recorded with the results.

## Observations

* Use the fixed first camera of the 55 KDAB recording pairs in the [weather grid](WEATHER_RESULTS.md). Include both existing profiles and every configuration. The second view may constrain which exposures were recorded in the archive. Ignore its detections, geometry, registration status, selected track and any stereo estimates. Reuse the original simulated 1 Hz [packet schedules](PIXEL_CLOCK.md).
* Choose the track appearing on the most distinct first-camera frames in slots 0–59 at 30 Hz. Require at least 15 detections and a strict lead over the runner-up. Do not query the report, labels, position truth, apparent target size or future detections to choose an identity. Freeze the choice at 2 s. A gap does not authorize reassignment. Preserve absent and ambiguous outcomes.
* Use the lower image anchor. Sample the closest observation within 50 ms of receipt time minus estimated age, breaking ties toward the earlier exposure. Never use a frame after receipt or before the lock time. Store exposure time, age, anchor, box dimensions, model, missingness and residuals. After selection, audit proximity of the anchor to the intended target using a radius of half its measured width or 8 px, whichever is larger. Do not condition the primary score on that audit. Proximity cannot prove identity.
* Project local east, north and up report positions through the realized intrinsics and extrinsics. Reject measurements behind the camera or outside the active sensor. Out-of-view reports need a separate absence rule in future work. Never count them as automatic detections here.

## Controlled contrasts

Use a primary shared timing correction estimated from separate simulated turns, 500 ms common report age plus ±50 ms jitter, 15% random loss and the original correlated measurement errors. Compare an uncorrected receipt-time alignment, an oracle nominal 500 ms correction without the jitter value, and an additional hidden 100 ms of target age under the shared correction. The optical recordings and underlying random arrays stay fixed across conditions.

Inject 0 and ±5, 10, 15, 20, 25, 40, 60 and 100 m along the instantaneous horizontal velocity, then perpendicular to it with positive displacement to the aircraft's right. Only the simulator uses the true motion vector to construct the test. The detector receives neither the sign nor the axis. The first comparison of interest is ±25 m along versus across the path. Additional analyses can test step and ramp onsets with separate versioned protocols.

## Outcomes and split

Use three disjoint windows of four scheduled receipts per 12 s history. Require at least two valid optical–report pairs per window. For a rectilinear camera, divide the mean two-dimensional report-minus-anchor pixel vector by focal length in pixels. Take its Euclidean length times 1,000. The result is a scaled tangent-plane displacement, approximately milliradians near the principal point. Also retain true angular separation of the two unit rays and pixel distance for each usable nominal observation. A single direction alone cannot identify metric depth.

Freeze a primary threshold of 5 scaled units, inclusive, for a descriptive operating point. The secondary test uses the empirical 99th percentile of nominal valid window scores from the other four aircraft seeds, separately per recognition profile under shared timing. Use the higher sample quantile, keep thresholds unchanged under timing stress and report test false alarms. No tuning on evaluation-seed outcomes. Report a minimum tested shift only when detection and coverage support it, specifying the target rate, sign, clock and false-alarm constraint.

Each model has 55 × 96 × 3 = 15,840 scheduled windows per treatment. These repeat nine simulated passages of five aircraft seeds. Group alternative views and skies by passage, keep model comparisons paired, show equal-passage weighting and leave-one-passage-out ranges. The small number of trajectories does not support a field failure-rate claim. Keep the 1 Hz draws, windows and frames distinct from the unit of replication.

## Reproducibility

Keep raw images, traces, parameters, models and scored observations in versioned private archives. Verify file hashes, source lineage, schedule and calibration before analysis. Publish reviewed aggregates, scripts and tests. Include blank or excluded outcomes in denominator checks and preserve exactly paired treatment records for later analysis.
