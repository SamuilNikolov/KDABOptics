# MicaPlex rooftop validation protocol

**The first visit tests whether a fixed camera and a passive report log can support a trustworthy comparison.** Collect a feasibility series before measuring detection performance. No field recording has qualified under this proposed protocol yet. Keep the [simulation study](PAPER_EVIDENCE.md), [public-video review](FLIGHT_RESEARCH.md) and future rooftop measurements separate.

## 1. Decide what can be claimed

| Evidence available | Appropriate endpoint | Withhold |
|---|---|---|
| Original video, independent frame labels | Track acquisition, localization error in pixels, continuity, apparent size and aircraft-type calls | Report agreement, metric position and event cause |
| Checked camera geometry, bounded exposure times, identified report source and defensible state-time interval | Bearing disagreement, temporal sensitivity, support and warning fractions on paired encounters | Absolute position error from one bearing, attribution of a navigation fault |
| Independently surveyed and timed reference trajectory with a known error budget | Reference-relative errors in position, course, altitude and speed, where reference precision permits | Assertions about interference without separate evidence of cause |
| Known offsets applied to a private copy of a recorded report stream | Incremental warning rate and delay relative to the unchanged stream | Natural-event sensitivity or an assumption that unchanged reports are true |

Use an approved observation location, passive reception and offline processing. Never transmit test messages. Keep the original video, receiver records, device details and association key private. Share only reviewed summaries. Do not rely on a phone GNSS fix as independent position truth for an aircraft.

## 2. Establish two independent calibrations

**Optical geometry.** Follow the [phone setup checklist](PHONE_PILOT.md). Start with one rigid, fixed physical telephoto lens at 4K30 when available. Run 1080p on a separate calibration clip or generate a paired downsample from the same master. Identify the latter explicitly. Record lens selection, focus, exposure, gain, stabilization, digital crop, orientation, dimensions, weather and light direction. Split recordings at any physical movement, lens change or unmodeled crop change.

* Survey the camera optical center and fixed landmarks in a common coordinate frame. Store horizontal reference frame, epoch, height datum, antenna offsets and transformation version. Use a documented common height system before projection. Ellipsoidal and orthometric heights differ by the local geoid separation. Barometric altitude needs separate treatment. [NOAA National Geodetic Survey, height relationships](https://geodesy.noaa.gov/web/science_edu/presentations_library/files/ESRI_SWUC_18Sept2012.pdf#page=34)
* Fit the exact lens mode and distortion before estimating pose. Use the rectified square-pixel pinhole workflow for the primary test. A fisheye comparison requires its own calibrated ray model and active image mask. The two projections are documented separately. [OpenCV pinhole model](https://github.com/opencv/opencv/blob/4.11.0/modules/calib3d/include/opencv2/calib3d.hpp#L52-L96) [OpenCV fisheye projection](https://github.com/opencv/opencv/blob/4.11.0/modules/calib3d/include/opencv2/calib3d.hpp#L3439-L3484)
* Reserve landmarks near the image center and edges solely for checks before and after each recording. Save signed residuals and out-of-image points. Proposed pilot criterion for precision analysis is a maximum held-out error of one scaled image unit at both checks, a fifth of the original warning threshold. Use the same norm and focal-length normalization as the [projection score](PROJECTION_PLAN.md). This is a design budget, not measured phone accuracy. If the check fails, keep the segment for optical studies and record the reason.

Use the [survey check](ROOFTOP_PROJECTION.md#checking-the-fixed-pose) to recompute the signed residuals with exactly the camera used for aircraft. Keep the surveyed coordinates fixed across the two observations. Check every withheld point separately before pooling flights.

**Exposure clock.** Log actual sensor exposure, exposure duration, frame sequence, scan direction, readout span and dropped frames. Preserve camera time and a separate mapping to a common reference. On Android Camera2 the sensor timestamp refers to the first active row's exposure start. The timestamp source determines which other clocks can be compared. A presentation timestamp alone does not establish exposure UTC. [Android capture timestamps](https://developer.android.com/reference/android/hardware/camera2/CaptureResult#SENSOR_TIMESTAMP) [Rolling shutter skew](https://developer.android.com/reference/android/hardware/camera2/CaptureResult#SENSOR_ROLLING_SHUTTER_SKEW)

1. Record independently timed visible transitions bracketing the analyzed interval and at least two separate check transitions inside it. Include integration and reference timing uncertainty. Document any common dependence on GNSS in the camera, reference clock and receiver.
2. Recover the exposure midpoint at the chosen reference row. Correct for actual sensor row after orientation and crop, or bound the timing variation. Measure the camera clock drift with the [independent exposure audit](EXPOSURE_CLOCK.md). Set the jitter allowance from the device checks before inspecting aircraft tracks.
3. For the proposed precision pilot use a 25 ms camera-side absolute uncertainty budget including any remaining row error. Require all check events to pass. At 60 m/s, 25 ms corresponds to 1.5 m of travel before projection. This budget does not cover report age. Retain the full uncertainty interval and record failures. Split clock discontinuities into separate segments.

The [joint sensitivity analysis](PROJECTION_ALIGNMENT.md) applied both proposed allowances to the simulated comparisons. A 25 m forward displacement introduced 920 new warnings. Of these, 826 persisted across the timing interval and 172 persisted under both timing and alignment changes. Save the actual signed residuals at the rooftop, even if a segment passes both checks.

## 3. Preserve the time represented by each report

Review the [timestamp sources](ROOFTOP_SOURCES.md) alongside the manifest. Record which event each field dates, how it was converted, which clocks it shares with other records and whether its error allowance covers a common offset. Check both the number of bounded pairs and the number of windows supported by at least two of them. A loss of pairs need not change window coverage.

Use the [version 2 timing record](ROOFTOP_EPOCH.md) for the pilot. Preserve the clock conversion and timestamp allowances separately. Link each new position to an independently documented epoch or a bound on age at first receipt. If neither exists, retain the slot as undated. The [simulation audit](PROJECTION_CLOCK_AUDIT.md) shows why even a close match to the requested image time is insufficient.

The U.S. ADS-B Out requirement specifies **at least** one position and velocity transmission per second in flight or moving on the surface. Its total measurement-to-transmission limit is 2.0 s, with compensation required for latency above 0.6 s. Those limits do not establish receiver or API delivery time. The simulated 1 Hz cadence, 500 ms common age, jitter and loss are experiment settings. [14 CFR § 91.227(e)](https://www.ecfr.gov/current/title-14/chapter-I/subchapter-F/part-91/subpart-C/section-91.227#p-91.227(e))

Prefer a local timestamped receiver log. Preserve every raw observation before making a 1 Hz subset. Separately record the represented position epoch or its bounds, transmission or receiver timestamp where available, source update, publication, local receipt and processing completion. Record the timestamp basis and precision for each. Preserve coordinate and altitude semantics, velocity, source type, integrity fields if available, duplication, gaps and association uncertainty. Do not populate unknown fields from a different clock.

Record which errors could repeat across the session and which vary by message. Distinguish an independently measured position epoch from one inferred from the same reported coordinates. The [timing sensitivity calculation](PROJECTION_TIME_INFORMATION.md) shows why the error in a common clock offset does not average down with more packets. If an epoch is unknown, preserve that uncertainty even when the frame and arrival clocks are accurate.

For OpenSky, keep `time_position` distinct from `last_contact` and the response timestamp. The position update can be missing. Retain `position_source`, `geo_altitude` and `baro_altitude` separately. A recent contact is insufficient to date a position or validate its height datum. Use a source with unknown represented time for a timing sensitivity analysis only. [OpenSky state-vector fields](https://openskynetwork.github.io/opensky-api/rest.html#response)

## 4. Freeze the comparison before evaluation

* Assign whole acquisition sessions to calibration, development or evaluation before examining results. Group recordings of the same flight across devices and clips. Avoid repeat aircraft across splits where verifiable and disclose overlap. Freeze model versions, thresholds, lens parameters, clock mapping, quality criteria, pairing rules and the analysis revision. Do not use any evaluation flight to fit pointing or time.
* Record continuously during each predeclared observation period. An ADS-B trigger could omit the very cases in which reports are missing. Log every consecutive encounter, including unresolved targets, poor visibility and outages. The [external catalog review](TARTAN_CATALOG.md) illustrates the risk of dividing simultaneous recordings between evaluation and development. A video-only reviewer marks entry into a fixed region and the passage interval without access to the projected report. A separate reviewer links the report stream using independent evidence where possible. Record uncertainty, adjudication and unlinked cases. Never choose the report with the smallest residual to validate a disputed association.
* Anchor a 15 s analysis interval to the first independently marked optical entry. Count radio-only encounters with no observed entry separately, outside the optical-window denominator. Use only the opening two seconds for track selection. For a secondary 1 Hz replay, take the latest distinct position received in each one-second interval ending at seconds 3 through 14. Exclude the left boundary and include the right. Do not reuse stale positions. Preserve native cadence for a separate result. Missing intervals remain missing. Report encounters lacking a complete observation interval and keep their scheduled windows in the availability ledger.
* Reuse the [fixed-threshold comparison](REPORT_PROJECTION.md) on the rectified view. Pair an already captured exposure within 50 ms of the estimated state epoch and never after the decision. Retain unsupported and ambiguous outcomes. Evaluate sensitivity over the recorded time uncertainty. If plausible timings change the conclusion, label it timing-sensitive. Keep the measured end-to-end delay separate from replay receipt time.
* For the paired offline study, preserve the unmodified stream. Vary only the copied coordinates according to the [constant](PROJECTION_PLAN.md) and [transient](PROJECTION_ONSET_PLAN.md) protocols. Define the offset axes using the recorded ground track where available and document this difference from simulator truth. Leave the association and optical observations fixed. Without a trusted state epoch, omit time-to-alert claims.

Report timing coverage, exposure selection and warning stability separately. The [time bounds](ROOFTOP_EPOCH.md) must keep the same update in its receipt interval. The fixed exposure and position intervals must both stay between the end of track selection and the earliest possible receipt. Their most distant endpoints must be at most 50 ms apart.

Use the [indexed exposure check](ROOFTOP_TRACK.md). Freeze every detection on the selected track before comparing reported positions. Check the nearest exposure to the midpoint of the position interval first on the recording and again on that track, choosing the earlier frame on a tie. Require both choices to pass the timing test. Use the selected observation in both conditions. Two such pairs in a window suffice for timing coverage. The [nearest exposure test](ROOFTOP_EPOCH.md#does-the-nearest-exposure-stay-the-same) checks whether competing frames could alter the choice.

For nominal alignment, [project each report and its displaced copy](ROOFTOP_PROJECTION.md) through the same calibrated camera. Keep the height fixed. Record missing course separately from a point outside the image. Retain every eligible update even when one projection falls outside. The [score check](ROOFTOP_SCORE.md) verifies each warning on the resulting report set and the frozen optical observations.

When a timing error is shared, apply one offset consistently to every affected comparison. Use the [timestamp solver](ROOFTOP_INTERVAL.md) to test nearest-exposure ties, tolerance and eligibility boundaries, and a point between successive boundaries using the measured exposure times. Recompute the decision using every contributing pair. The [simulated interval analysis](PROJECTION_INTERVAL.md) found changes even when both endpoints and the nominal alignment agreed. Report missing support separately from changes in the warning. Keep errors outside the common offset model explicit.

## 5. Report encounters before windows

Use the [timing inventory](ROOFTOP_COVERAGE.md) before optical scoring. Present the number of sessions, flights, unique aircraft where known, eligible intervals, observed exposures and distinct position updates. Report unresolved links, calibration failures, clock failures and [missing comparisons](PROJECTION_SUPPORT.md) separately. Retain each passage even when no window was usable. Give the [number of usable windows per encounter](PROJECTION_ENCOUNTER.md) and separate complete from partial histories. The [simulated comparison](PROJECTION_COMPLETENESS.md) illustrates how one recording can dominate a partial group. Give both the fraction of all scheduled windows that warn and the conditional fraction among supported windows. Count unmodified-stream warnings as discrepancies unless independent reference evidence establishes a false alarm.

For each paired shift, report gains and losses with identical packet inclusion, shifted-only loss of support, first decision time, prior warnings and last supported follow-up. Summarize by flight and acquisition session, with pooled window counts for transparency. Do not construct independent-binomial intervals from repeated frames, views or packet draws. Dependence within groups and a small number of groups can produce misleading precision. [Cameron and Miller, 2015](https://cameron.econ.ucdavis.edu/research/Cameron_Miller_JHR_2015.pdf)

For the offline 25 m forward condition, use the [paired outcome check](ROOFTOP_PAIRED.md) after timing review. Keep the selected optical track and exposure for each contributing update fixed. Record the four report slots in each condition. Count a gain only when a quiet original changes to a warning on the same reports. The reverse is a loss. If both comparisons are usable but the slots differ, count that separately from a gain or loss. Also record windows usable only before the shift, only after it, or in neither condition.

The primary descriptive rates divide gains and losses separately by three times the number of optical entries, including entries without a usable comparison. Report the matched fraction with this same denominator. For the conditional response divide gains by the number of matched windows with a quiet original. Record this fraction as undefined if there were none.

For the [comparison of directions](ROOFTOP_PROJECTION.md#comparing-directions), restrict the numerator to quiet originals with identical report membership in the original, forward and rightward conditions. Report the difference between rightward and forward gains both per scheduled window and per common quiet window. Retain the gains on each direction's own set separately.

For each rate per scheduled window, show the pooled fraction, the mean of the fractions within flights and the mean of the fractions within acquisition sessions. A flight observed in several recordings contributes all its windows to its own fraction and one term to the flight mean. A session with optical entries and no usable comparisons contributes zero to the mean matched fraction. A session with no optical entry contributes only to the separate acquisition inventory. Retain the counts behind all three summaries.

Keep the first visit descriptive. Estimate between-session variation and missingness before fixing the size and precision target for a later independent evaluation. Flight-level effects, temporal uncertainty and failure counts should remain recoverable from the private analysis records.

Use the [first-warning protocol](ROOFTOP_FIRST_SIGN.md) to record the fitted sign at each displaced stream's own first warning. Keep missing coverage, a quiet replay, an unavailable fit and a nonpositive sign separate. Changing reported courses have their own diagnostic. The nominal decision time excludes data delivery and processing.

For each first warning, retain the [signed distance across the observed bearing](ROOFTOP_DISTANCE.md). Keep three quantities separate. The observed discrepancy requires no known shift. The shift applied to a copy gives a known change only on fixed pairs. Absolute error requires an independently timed reference and an uncertainty bound for each included report.

If independent references are available, [bound the number of transverse estimates within 5 m](ROOFTOP_DISTANCE.md#scoring-a-bounded-reference). Keep a separate count of unresolved intervals and missing references. Report the full schedule even when only a subset has a reference.

## Existing software checks

```powershell
python -B -m unittest airwatch.test_landmarks airwatch.test_align_exposures airwatch.test_image_session
python -B -m airwatch.align_exposures --marks docs/examples/synthetic_marks.csv --exposures docs/examples/synthetic_exposures.csv --jitter-ms 1.5 --budget-ms 25
```

The [private manifest check](ROOFTOP_MANIFEST.md) combines the proposed timing, geometry, coverage and split checks in one offline review. The [recorded-image sensitivity analysis](PROJECTION_RETIMING.md) tests a common alignment offset on simulated aircraft. Neither supplies field measurements.

The example above is synthetic. The commands exercise geometry, exposure timing and session analysis separately. The collection procedure and independent review remain necessary.
