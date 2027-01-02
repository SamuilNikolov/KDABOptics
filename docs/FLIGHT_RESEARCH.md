# Fitting one camera to a sparse flight archive

**One real landing yielded one comparison under a trial clock.** The fitted airplane was 99 m ahead of the reported station. Moving the trial touchdown time later by 1.44 s would erase the gap. The archive and camera do not establish a navigation error. No detection rule has changed in the tower.

## What the camera can support

### Rendered camera measurements and real footage

A [KAGC catalog audit](TARTAN_CATALOG.md) found seven rain dates among 550 videos. An independent optical replay still requires raw footage and checked timing. The audit measures sampling opportunities only.

The [paper evidence summary](PAPER_EVIDENCE.md) links the four manuscript figures to their inputs and identifies two supplementary plots. It separates optical coverage from warning rates and includes the sensitivity of the calibrated threshold to a single training recording.

The [single-camera projection test](REPORT_PROJECTION.md) compared a projected 1 Hz report with the independently selected visual track. In this geometry a 25 m rightward shift triggered 11,102 warnings and a forward shift just 1,625 over the same usable windows. Without a shift there were 756 warnings. Another 4,738 scheduled windows lacked usable evidence.

The [paired age analysis](PROJECTION_AGE_PAIRS.md) retained 11,092 windows across all permitted image timing choices. Adding 100 ms of unreported age reduced the number of new warnings for a 25 m forward discrepancy by 79 to 373 and increased the count for the same distance behind by 37 to 349. The replay varied the requested image time by up to 25 ms per report.

A [matched geometry test](VIEW_GEOMETRY.md) assumed exact image positions on ten new simulated motions. A 25 m forward displacement triggered 163 new warnings near the flight axis and 2,214 from a more oblique view, each over 2,880 scheduled windows. An extra 100 ms of hidden delay cut the oblique count to 1,622. The detector has yet to be evaluated on these paths.

The [A320neo replay](OFFSET_DEMO.md) follows a simulated arrival through three four-report tests. An injected 25 m forward shift measured 18.9 m and missed the 20 m threshold. A later backward shift measured 32.1 m and triggered an alert. In rain the first test lacked enough pairs to decide.

The [rendered KDAB comparison](PIXEL_CLOCK.md) applied timing estimated from separate simulated turns to measured stereo tracks. False warnings fell from 1,773 to 11 on 3,676 matched windows. [Screening unreliable comparisons](REPORT_SCREEN.md) left most errors unresolved. The [signed error analysis](ERROR_TERMS.md) traced an unusually strong directional imbalance to a 10.96 m optical lag on one sunset crossing.

Replaying [recorded processing times](OPTICAL_CUTOFF.md) revealed a strong dependence on [when 1 Hz reports arrive between camera fits](PACKET_PHASE.md). Projecting a completed optical state for up to 200 ms preserved most of the comparisons. The [timing memory](AGE_MEMORY.md) and [confirmation tests](VECTOR_CONFIRM.md) examine missing or late packets separately.

On two real recordings, [refining visible engine centers](EXIT_REFINEMENT.md) improved strict image localization. Incorrect landmark selection and missing independent calibration still limit real-world range estimates.

### What changed after checking the difficult passages

An [analytical third camera](THIRD_BEARING.md) eliminated every usable comparison in 89 of 96 settings after a five-pixel error on a replacement track. Report both the false-warning count and the number of comparisons that remained possible.

The [stereo acquisition audit](ACQUISITION_GAPS.md) found that a changed tracker identifier hid 296 compatible second-camera detections in rain. At sunset the same camera frequently lacked a nearby detection. [Checking earlier images](WITNESS_GATE.md) recovered 47 position estimates and 91 four-report windows in rain. Only 26 recognized a forward 25 m shift. A [five-pixel replacement error](SUBSTITUTION.md) caused 71 false warnings on those 91 windows. Keep replacement tracking experimental.

The [optical depth comparison](ANCHOR_DEPTH.md) trained models on other simulated aircraft. Choosing a robust model for each known sky reduced pooled matched moving-camera position error from 3.02 to 2.55 m. Three checks limit the conclusion.

* [Giving each flight path equal weight](DEPTH_GROUPS.md) reduced the gain to 0.24 m. An apparent backward detection improvement reversed from +1.01 to −0.45 percentage points.
* [Selecting the wrong sky model](SKY_TRANSFER.md) could raise false warnings from four to 80. Actual field lighting is unknown.
  [Selecting from camera color](SKY_CHOICE.md) matched all 15 original sky labels, but a warmer color balance produced 86 false warnings with normalized RGB.
  [Requiring two color checks](SKY_GUARD.md) capped the observed false count at nine across eight new stresses, mostly by reverting to pooled calibration.
* [Applying the models after a rainy track change](RESTORED_DEPTH.md) worsened position error for every tested correction.

On real footage, [contrast and symmetry](REAR_SYMMETRY.md) and [training across recordings](REAR_RANK.md) each recovered one more single-frame Bucharest localization. Neither improved the confirmed tracker there.

[Narrowing the scale search](SCALE_WINDOW.md) brought the median single-worker cost down to 3.9 ms in Bucharest. It lost four usable candidates on the 19 reviewed frames and still exceeded the frame budget during full refreshes.

### Verify the published tables

From the repository root, run the following with standard Python alone.

```powershell
python -B -S -m unittest airwatch.test_optical_tables airwatch.test_clock_tables
```

The [optical table tests](../airwatch/test_optical_tables.py) reconcile acquisition and restoration counts, zero-offset controls, preset matches, paired denominators, equal-passage effects, omission ranges and real-video choices. The [timing checks](../airwatch/test_clock_tables.py) cross-check earlier timing and review tables. These tests validate published arithmetic and consistency. Replaying the measurements requires the original local inputs listed in the linked studies.

### Clock calibration and position age

In a [controlled KDAB turn experiment](LAG_MOTION.md), fitting a clock to the target could absorb a displacement that followed its course. [Calibrating on other aircraft](LAG_POOL.md) raised correctly signed +25 m warnings from nine to 503 on the same 642 simulated sequences. This assumes the same clock error on all aircraft. These are analytical stereo sightlines with known associations.

[Adding 100 ms to the target's position age alone](TARGET_AGE.md) cut correct warnings from 617 to 323 on the larger set of 768 usable sequences. A separate packet age measurement helped under the simulation assumptions. [Errors shared by two timing sources](AGE_FAULTS.md) can defeat that protection. The [clock bounds](AGE_ENVELOPE.md) and [shared fraction tests](SHARE_RANGE.md) quantify what prior knowledge would be needed. The [passage sensitivity analysis](TIMING_GROUPS.md) separates the effect of removing one simulated trajectory from the effect of resampling packet noise.

On real footage, the [cross-recording evaluation](CLIP_CHOICE.md) and [trailing confidence tests](RELATIVE_PEAK.md) measure engine landmark localization. Those clips lack the independent timing and position references needed to validate the simulated displacement measurements.

### Additional experiments

The [continuous replay](ROLLING_EVIDENCE.md) compares 1 Hz response delays and false directions under hidden age. The [position epoch test](EPOCH_PATH.md) compares optical interpolation with projecting the latest camera state backward. The [stereo timing study](ADMISSION.md) measures dropping pairs before processing. The separate [rear-view experiment](REAR_PAIRS.md) uses two actual recordings and reports image errors only.

The [zoom replay](DIGITAL_ZOOM.md) tests the case where only one camera changes magnification. The [downwind survey](ASPECT_SURVEY.md) checks which simulated stereo layouts can support receding and broadside traffic before acquiring more pixels.

An [independent position timestamp](EPOCH_WITNESS.md) helped recover simulated along-track shifts. The [outage experiment](AGE_BREAK.md) found that a change in source age can be invisible between two trustworthy timestamps.

The [hidden-age stress test](FRESHNESS_ANCHOR.md) shows how a 500 ms change in the unreported age of the source position can erase a forward 25 m shift despite improved camera accuracy.

The [bounded position experiment](BOUNDED_ANCHOR.md) and [balanced replay](BALANCED_ANCHOR.md) test how optical reference points affect the 1 Hz comparison. A [real arrival review](RELOCK_TRIAL.md) found a false feature restart between scoring frames. The [scale check](PREGAP.md) is a retrospective diagnostic.

The [analysis dataset](ANALYSIS_DATA.md) preserves simulated optical states, report histories and per-method decisions. Real measurements stay separate and retain clip-relative times. The [ground stripe study](STRIPE_REFERENCE.md) found no usable approach confirmation for a third ground reference.

The [matched model experiment](PAIRED_MODELS.md) documents which position gains hold on exactly the same exposures. The [label persistence check](VOTE_PERSISTENCE.md) compares two testbed configurations and the single field recording. More consecutive votes did not reliably prevent a prolonged type error.

The [completed weather grid](WEATHER_RESULTS.md) covers five skies at each camera configuration. With one simulated passage removed at a time, Guarded consistently improved along-runway error and increased vertical error. The speed difference changed sign.

The [matched camera controls](FIXED_CONTROLS.md) recovered more positions with a fixed crop and exposed the difference between correcting a type error and withholding a label. The [signed-error study](DIRECTIONAL_ERROR.md) separates position, clock, motion and report contributions to the 1 Hz comparison.

A [second real recording](INTAKE_SPACING.md) tests six size measures against engine separation. The [range experiment](SIZE_TRANSFER.md) evaluates those measures on simulated passages with known distance. [Irregular output timing](IRREGULAR_CLOCKS.md) shows why a count of delivered frames can lose time across missing images.

The [deadline replay](QUEUE_DEADLINES.md) shows why a frame selection that fits the original processing budget can fail when the detector runs again. On the real approach, [automatic box growth](FIELD_SCALE.md) also diverged from measured wheel spacing after a short calibration.

In the [paced camera experiment](PACED_DISPATCH.md) even the best fixed schedule missed most exact comparisons at 100 ms. A [timestamp substitution test](PACED_CLOCKS.md) showed that using processing completion as the exposure time can generate a false position discrepancy under load.

The [calibration replay](CAMERA_GEOMETRY_REPLAY.md) isolates how small pose and focal errors change position and speed on fixed simulated tracks. The real panning clip lacks that independent calibration.

A [two-camera simulation](PERSISTENT_GAP.md) now separates a discrepancy already present at first sight from one starting partway through the recording. The [clock tests](ABSOLUTE_CLOCK.md) show what can go wrong when treating a receipt time as a position time. These experiments do not supply missing timing or geometry for the real landing.

The [zoom ambiguity test](FOCAL_AMBIGUITY.md) found two paths 80 m apart at the comparison instant with identical predicted wheel spacing in all 629 real frames. Each used less than 3% focal variation. A third landmark helped, but changing its marks by one pixel changed the preferred path.

An [image-based reference check](RESECTION.md#3-what-the-online-landing-actually-supports) found no usable skyline in 21 early approach samples. No adjacent one-second pair met the minimum feature count either. A later view of the runway cannot establish the earlier camera orientation and zoom.

A panning telephoto recording shows a head-on approach, a close pass and tire smoke. We used a known aircraft type, its gear dimensions, a published runway axis, a nominal aiming block and hand-picked wheel positions. No archived positions or speeds went into the image scale or motion fit. Flight data entered the time alignment. The fit is retrospective and requires calibration.

- During a 0.818 s ground-reference window, 14 hand-marked frames gave **138.5 kt** using [nominal FAA paint dimensions, section 2.6](https://www.faa.gov/documentLibrary/media/Advisory_Circular/150_5340_1l.pdf) and [Airbus wheel geometry](https://www.airbus.com/sites/default/files/2023-05/Airbus-techdata-AC-A320_0523.pdf#page=46). Weak perspective gave 138.9 kt. The internal scatter of 0.45 m excludes systematic errors in the physical references.
- Two dark tire groups were located in 629 earlier frames. The far-branch range fit gives **133.7 kt** averaged over 21.5 s. This uses a fixed effective focal length inferred from the terminal pass. The optical station residual about the fitted line has 4.2 m RMS scatter. All frames share the same assumptions. Changing focal scale by ±5% produces speeds from 127.8 to 139.8 kt. A comparison to a snapshot of 133 kt does not prove sub-knot accuracy.
- The camera measures a relative tire gap only near the ground, about 0.56 m at 0.58 s before smoke with zero set at smoke. With the airplane against a blank sky there is no measured pitch or horizon reference. A 3° glide scenario with a four-second flare predicts a height 13 ft below an approximate pressure-corrected estimate at the comparison frame. Allowing 2.5°–3.5° changes the scenario by about ±44 ft. No vertical error has been validated.
- Between the two optical windows the display uses a cubic interpolant matching both endpoint velocities. It carries no additional independent information. No extra radio samples were manufactured.

The [archive](https://www.adsbexchange.com/data-products/sample-data/) is sparse. Inter-report displacements and times imply 236 and 73 kt on successive segments. The three speed fields are 157, 136 and 133 kt. To test a clock, we advanced the earliest approach point to optical contact at the paint-crossing speed. That extrapolates roughly 108 s beyond what the short paint fit can justify. Using the middle point instead moves the clock by 23.6 s. The last point is the single comparison under the first clock. Using the last point itself for calibration forces agreement. The matching airline record supplies a minute only. A separate, validated clock is essential.

The recording, attribution, case identifiers, flight archive and local demonstration are outside this repository. This is an exploratory development case. It does not establish the prevalence of discrepancies or operational detection performance.

The [follow-up tire clearance study](FLARE_RULER.md) uses later rollout frames to set ground level. It measured 1.15 m/s of tire descent during the last 0.68 s of visible approach. The fitted crossing preceded the smoke mark by 53 ms. That relative event comparison cannot establish UTC or sky altitude.

The [second runway feature](SURFACE_REFERENCE.md) retained 19 heights and rejected the late reference after a change in the apparent ground edge. The [independent camera checks](SURVEY_GATE.md) address a separate issue in simulation. If an image template and its landmark coordinates share a position error, both can agree while the aircraft is reconstructed in the wrong place.

The [position timing audit](AGE_PROVENANCE.md) found a zero update age on the archived snapshot, without an independent clock for the position measurement. Synthetic 1 Hz replays show the cost of trusting an invalid zero and the effect of shared clock offsets on detection.

The [assignment replay](REPORT_ASSOCIATION.md) tests what happens when that shifted position also selects the optical track. A fast neighboring target can hide a discrepancy, while a tracker ID swap can create one. The archive lacks independent time and identity observations for validating these scenarios.

## Can a shared clock shift reconcile the archive?

No shared shift changes the time intervals between reports. We tested a different question with the [timing consistency check](../airwatch/report_timing.py). If positions are exact and motion stays inside a chosen forward speed range, how much would individual report times need to move? For each segment of distance D, duration must lie between D divided by maximum speed and D divided by minimum speed. Over every contiguous chain, the two endpoint corrections can absorb at most twice the allowed per-report time change. The largest violation divided by two gives the minimum common correction bound. The tool leaves the source unchanged.

| Assumed speed range throughout final | Minimum bound per timestamp | Middle correction if the two outer times are exact |
|---|---:|---:|
| 120–170 kt | 10.02 s | +20.03 to +29.05 s |
| 100–200 kt | 6.95 s | +13.90 to +32.30 s |
| 80–230 kt | 2.35 s | +4.70 to +34.70 s |
| 70–240 kt | 0 s | No change required |

These ranges are hypothetical. The check permits arbitrary speed changes within each band. It cannot identify a faulty timestamp, a position error or a cause. Under the 100–200 kt assumption, holding the reported intervals fixed instead would leave the first displacement at least 622 m too long and the next at least 715 m too short. The two errors partly cancel across the full leg. Checking only the endpoints loses that warning.

Replaying the first-anchor extrapolation with different assumed mean speeds over the long gap changed the final camera-minus-report residual from **−96 m at 135 kt to +177 m at 140 kt**. Both comparison times fall in the measured wheel-spacing interval. This sensitivity rules out using the earlier +99 m example as a validated discrepancy. The tower has no automatic time repair. Run `python -B -m unittest airwatch.test_report_timing` for synthetic examples.

### How much station uncertainty would make the reports consistent?

Allowing each report to move independently by half a second still requires an along-track tolerance of at least **332 m** somewhere in this three-report sequence under a 100–200 kt speed envelope. This exceeds the magnitude of the single trial camera comparison. It does not locate an error in the last report. The sequence can fail for reasons unrelated to the camera, including our assumed motion envelope.

The [joint consistency check](../airwatch/report_frontier.py) minimizes the largest absolute station correction across the entire approach, subject to a limit on each individual timestamp correction. Corrected times must remain ordered. For every consecutive pair, corrected station difference lies between the segment's lower and upper speeds multiplied by corrected elapsed time. The middle sample has one shared correction for both legs. A uniform change to camera UTC cannot alter any of these constraints.

| Segment speed assumption | Exact times | ±0.5 s | ±1 s | ±2 s | ±5 s | Time tolerance for zero station correction |
|---|---:|---:|---:|---:|---:|---:|
| 100–200 kt | 357 m | 332 m | 306 m | 255 m | 100 m | 6.95 s |
| 120–170 kt | 618 m | 587 m | 557 m | 495 m | 310 m | 10.02 s |
| Endpoint speed range expanded by 10 kt per side | 657 m | 626 m | 594 m | 531 m | 341 m | 10.39 s |

The third scenario uses the two reported ground speeds on each leg as a hypothetical envelope for along-track speed. It is only a sensitivity check. The values are minimum required tolerances, not observed navigation errors, confidence intervals or estimates of ADS-B latency. They describe this archive excerpt only. The public tests compare the linear program with an exact constant-speed result and the independent time-only calculation. Run `python -B -m unittest airwatch.test_report_frontier` with NumPy and SciPy. The archive remains local.

## Can brightness changes break the wheel measurement?

On the same real approach we replayed 631 frames using identical aircraft boxes and camera calibration. The baseline finds two dark wheel groups using a threshold of 85 on an eight-bit image. A local variant uses the midpoint of the first and 65th brightness percentiles in the wheel region. A third fits a linear horizontal brightness ramp to a narrow band below the aircraft and normalizes the crop before applying the local rule. It abstains on a cluttered reference strip, a cropped reference or less than 20 levels of contrast after normalization. Use this only for unobstructed sky under the wheels.

| Condition | Fixed pairs | Local pairs | Sky-normalized pairs | Speed from sky-normalized fit |
|---|---:|---:|---:|---:|
| Original video | 629 | 631 | 631 | 133.89 kt |
| 42% brightness | 0 | 631 | 631 | 133.90 kt |
| Gamma 0.55 | 68 | 631 | 631 | 133.90 kt |
| 52% brightness plus 106 levels | 0 | 631 | 631 | 133.88 kt |
| 8% brightness plus 145 levels | 0 | 0 | 0 | Withheld |
| Horizontal gain from 0.30 to 1.00 | 0 | 0 | 631 | 133.90 kt |

[Full brightness comparison](metrics/axle_contrast.csv). The table counts candidate pairs. Only twelve frames have approximate hand-marked wheel centers. On the original footage, both centers were within three horizontal pixels on 11 of 12 checks with the fixed rule and 12 of 12 with the other two. Moving the detector region up by 14% of box width tests spurious pairs on other parts of the same airplane. On original frames the three methods produced 9, 4 and 0 pairs there, respectively. Under gamma lift the local rule produced 25 such pairs and the sky-normalized rule produced none. The upper regions are a stress check, not independently labeled negative scenes.

The initial fixed-threshold demonstration is unchanged. These are deterministic image intensity transformations on one real flight. The sky rule was added after seeing the gradient failure. Neither independent flights, actual rain, low-angle sun, motion blur nor detector sensitivity to the transformations were tested here. Stability does not establish speed accuracy. To repeat on a local clip, pass a chronological sequence of grayscale crops, detector boxes, source seconds and optional hand labels to [the comparison routine](../airwatch/axle_contrast.py). Include at least 22% of box width above the lower box edge and 6% below it. Only fits spanning at least ten seconds and 30 usable measurements are reported.

## Can wheel geometry remove zoom error?

The sign of the apparent position gap changed on the same real landing and at the same trial time. The earlier fixed-focal estimate put the camera 99 m ahead of the report. Using the three wheel groups put it **44 m behind**. Neither is independently validated.

We marked the nose-gear center in 21 source frames near integer seconds 4–24, alongside the earlier two main-wheel centers. The ratio of nose displacement from the main-gear midpoint to main-gear width cancels a common focal length and crop translation. The [pinhole inversion](../airwatch/gear_aspect.py) uses the existing 12.64 m wheelbase, 7.59 m track and 242.32 m camera offset from the later paint fit. It assumes horizontal, centered panning and a supplied aircraft aspect bias. Range is limited to one through forty times the lateral offset. A straight-line fit gives speed and station. Only the later clock comparison uses the archive.

| Assumption | Speed | Station at the trial time | Camera minus archive |
|---|---:|---:|---:|
| Main gear only, fixed focal length | 133.7 kt | −1,310 m | +99 m |
| Three groups, aligned | 148.2 kt | −1,453 m | −44 m |
| Three groups, −0.5° bias | 134.4 kt | −1,357 m | +52 m |
| Three groups, +0.5° bias | 164.4 kt | −1,562 m | −153 m |

The three-group fit has 37.3 m RMS scatter. Moving every nose mark one native pixel left or right changes its aligned speed to 138.9 or 158.4 kt. Some marks overlap a strut. The main-gear-only comparison uses many more samples and different time coverage. These methods share a camera calibration, a flight and a trial clock. Agreement after choosing a bias would be circular. Neither approach independently measures sky altitude.

In a [separate controlled study](metrics/gear_trials.csv), 2,048 simulated head-on passes share identical parameters across methods. A 3D projector follows the main axle. Each pass uses 21 observations over 20 s at 60–75 m/s, with 240 m lateral offset. Vary focal length linearly up to ±5% from its midpoint. With clean landmarks and aligned heading the three-group fit removed nearly all zoom error. Adding independent 1 px Gaussian errors and up to ±1° constant yaw changed the result.

| Combined stress | Median absolute range error at midpoint | Median absolute speed error | 95th percentile speed error |
|---|---:|---:|---:|
| Three groups, no focal input | 107.70 m | 15.42 kt | 39.64 kt |
| Main gear, fixed focal length | 6.50 m | 8.28 kt | 16.60 kt |
| Main gear, exact focal log | 4.21 m | 1.16 kt | 3.45 kt |

For a field capture, lock zoom or record calibrated focal length in pixels including any crop or stabilization changes. The simulated exact log is optimistic. Reproduce with `python -B -m airwatch.gear_trials Results/gear.csv` and `python -B -m unittest airwatch.test_gear_aspect`.

## Does a better pixel fit mean better range?

**The model that fit the pixels best gave the worst synthetic range.** The [three-wheel sequence fit](../airwatch/wheel_bundle.py) uses the same 21 real frames as the aspect test. Each frame has its own unknown horizontal translation. Subtract the mean horizontal coordinate across the three groups, project them from one constant-speed straight path and fit the remaining position differences by least squares. This removes the pan translation. It assumes local centering, known lateral offset and level gear. A constant fitted aspect term can absorb several calibration errors. It cannot establish the aircraft's true yaw.

| Lens treatment on the real pass | Fitted aspect | Centered RMS | Speed | Camera minus archive at trial time |
|---|---:|---:|---:|---:|
| Fixed focal, aligned | 0° | 1.866 px | 135.6 kt | +74 m |
| Fixed focal, fit aspect | −0.89° | 0.484 px | 134.2 kt | +93 m |
| Linear zoom, fixed midpoint focal | −0.92° | 0.466 px | 134.8 kt | +93 m |
| Linear zoom, fit midpoint focal | −0.72° | 0.454 px | 138.0 kt | +65 m |
| Separate scale each frame | +0.08° | 0.362 px | 156.4 kt | −75 m |

These are in-sample fits. The fixed scale comes from the later paint pass. The last model has one scale per frame so it can absorb errors in pose and wheel clicks. The original constant-speed projection for time alignment is unchanged. No report entered the spatial fit. The gap can still change sign without any change to the report or trial time.

### Controlled validation

[Matched numerical results](metrics/wheel_bundle.csv) use a separate 3D landmark projector with 128 passes per scenario, a known aircraft model and independent 1 px Gaussian noise on each horizontal coordinate. Measure range at the middle of the 20 s interval. Every treatment sees the same random draws. Nominal lateral offsets span 180–320 m, speed 60–75 m/s and aspect ±1°. The combined stress adds linear focal changes up to ±5% about the middle, aspect drift up to ±0.5° about the middle and an offset error up to ±10 m. The logged treatment receives the exact focal length for each exposure. Real footage lacks that log.

| Combined stress | Median range error | 95th percentile | Median speed error | Within 10 m |
|---|---:|---:|---:|---:|
| Fixed focal, aligned | 10.28 m | 26.65 m | 5.90 kt | 61 / 128 |
| Fixed focal, fit aspect | 3.72 m | 11.83 m | 5.72 kt | 116 / 128 |
| Linear zoom, fixed midpoint focal | 3.87 m | 11.53 m | 2.72 kt | 115 / 128 |
| Linear zoom, fit midpoint focal | 97.36 m | 291.37 m | 9.13 kt | 6 / 128 |
| Separate scale each frame | 252.48 m | 675.85 m | 28.61 kt | 2 / 128 |
| Exact focal log, fit aspect | 3.20 m | 9.87 m | 1.02 kt | 123 / 128 |

All 128 passes solved in each cell. Estimates at solver bounds remain in the results, including 23 free-scale fits in the combined case. Offset error is the difference between the assumed and simulated lateral position. With known midpoint focal length, a linear zoom term reduced median speed error under zoom alone from 5.86 to 1.47 kt. A rooftop test should log effective focal length and any digital crop per frame, or lock both. Estimating the scale purely by minimizing pixel error is unreliable in this geometry. This controlled test uses the same basic camera assumptions and straight paths. It gives no validated real-world range or altitude precision.

Run `python -B -m airwatch.wheel_bundle_trials Results/wheel.csv` and `python -B -m unittest airwatch.test_transfer_fit` for the synthetic validation and numerical tests.

### Which scale assumption predicts later wheel spacing?

In a new retrospective replay of the same 21 annotated samples, the fixed-scale fit predicted the last seven samples with 1.36 px RMS error. Letting the model fit both the initial scale and a zoom rate lowered the training error but increased later error to 3.43 px.

The [forecast experiment](../airwatch/wheel_holdout.py) fits samples near seconds 4–17. It predicts the relative horizontal positions of three wheel groups at seconds 18–24 without those seven sets of marks. We subtract the mean of each triplet to remove pan translation. The earlier paint calibration, measured near 35.7 s in the same recording, supplies the nominal focal value and lateral offset. This uses a **later calibration** and previously inspected images. It is a test of relative geometry, not a live forecast or an independent flight. The aircraft report never enters the fit.

| Treatment on real footage | Fitted speed | Early RMS | Later RMS |
|---|---:|---:|---:|
| Fixed focal, fit aspect | 132.7 kt | 0.47 px | 1.36 px |
| Linear zoom, nominal at early midpoint | 128.6 kt | 0.44 px | 3.79 px |
| Linear zoom, nominal at later paint pass | 167.0 kt | 0.43 px | 6.58 px |
| Fit both scale and zoom | 162.4 kt | 0.38 px | 3.43 px |

Moving all early nose marks one pixel to either side changed the fixed-scale speed to 132.2–133.2 kt. It changed the paint-anchored linear zoom estimate to 159.6–176.0 kt. We kept the exact same seven validation samples. No claim about true speed follows from the smallest validation error.

[Independent simulated projections](metrics/wheel_holdout.csv) use 128 histories per case, each sampled at 21 one-second epochs, with 1 px independent landmark noise. Compare the first 14 samples against the last seven. The lateral separation ranges from 180 to 320 m and speed from 60 to 75 m/s. A later calibration occurs 12 s beyond the last image. Linear zoom changes focal length by up to 5% per ten seconds relative to the midpoint. The stop case freezes the scale after the last image. The step case changes the calibration scale only after the last image. The mixed case includes continuing linear zoom, ±0.5° aspect drift about the midpoint and up to 10 m lateral calibration error. Logged receives exact focal values for each exposure. All other methods use one later value. The default drift slope allows ±10% from the opening midpoint. The later anchor allows up to 25% deviation from its reference over the fitting samples.

| Mixed stress | Median later RMS | Median final range error | Median speed error | Fits at bounds / 128 |
|---|---:|---:|---:|---:|
| Fixed focal | 1.65 px | 14.28 m | 15.08 kt | 0 |
| Linear zoom, nominal at early midpoint | 2.40 px | 66.91 m | 13.96 kt | 0 |
| Linear zoom, nominal at later calibration | 2.51 px | 16.96 m | 24.97 kt | 35 |
| Fit both scale and zoom | 2.54 px | 81.69 m | 24.91 kt | 53 |
| Exact focal values | 1.39 px | 14.69 m | 2.22 kt | 0 |

All fits, including boundary solutions, count. In the mixed case exact focal values helped speed considerably, while only 47 of 128 final ranges landed within 10 m. Even a small pixel error can hide substantial depth error. The field priority is to lock the optical setup or record its effective scale for every exposure, and validate range against independent measurements.

Run `python -B -m airwatch.wheel_holdout Results/holdout.csv` and `python -B -m unittest airwatch.test_wheel_holdout` to reproduce the numerical test.

## Controlled camera sensitivity

[Six matched conditions](metrics/axle_sensitivity.csv) use 2,048 analytic 3D passes per condition. The forward model projects both axle endpoints independently into a tracking pinhole camera. The inverse assumes horizontal flight geometry and the correct far branch. It fits a line to 81 observations over eight seconds. For separation from the real recording, these synthetic trials start from known camera offset and nominal focal length. They do not test pixel segmentation, weather, detection or the uncertainty of calibrating focal length from the same video.

| Projection condition | Median absolute range error | Median absolute speed error | 95th percentile speed error |
|---|---:|---:|---:|
| Ideal projection with simplified inverse | 1.53 m | 0.17 kt | 0.24 kt |
| 1 px standard deviation in measured spacing | 1.72 m | 0.95 kt | 3.26 kt |
| Spacing noise and up to 4° yaw | 8.87 m | 0.98 kt | 3.32 kt |
| Spacing noise and varying zoom | 2.46 m | 21.12 kt | 43.96 kt |
| Spacing noise, yaw and varying zoom | 9.07 m | 21.01 kt | 44.04 kt |
| Same mixed cases with exact per-frame focal length | 8.86 m | 0.98 kt | 3.35 kt |

The end-to-end focal change is uniformly distributed between −10% and +10% of the nominal value over eight seconds. Accurate per-frame calibration is a best-case control. Even the ideal projection has a median absolute altitude scenario error of 21.6 ft because the simulated slope and intercept vary. A rooftop trial should lock the lens and stabilization crop or log effective focal length per frame. Calibrate the horizon and confirm against surveyed reference features.

## Does fitting the clock absorb a real shift?

The [completed timing study](CLOCK_CONCLUSION.md) verified all 6,069 blocks and measured the displacement lost to clock fitting on equal evidence. The historical snapshots below are retained for comparison.

[Initial 100 complete blocks](metrics/flight_clock_100.csv) reuse 24 saved KDAB optical tracks across light, heavy and squall scenes. Each block contains 480 randomized combinations of scene, timing condition and shift magnitude. Each combination reuses identical evidence for zero, positive and negative arms. These are **48,000 draws from fixed recordings**, not independent flights. Fourteen views are development cases. The ten evaluation views contain A320neo and DA62 passes. These views have been used in earlier studies.

A source timestamp is sampled at 1 Hz with 15% independent loss, correlated position noise, a random initial camera offset within ±0.5 s and an injected station step after 8 s. The search uses ±1.2 s in 10 ms increments. Position shifts enter the signed tangent residual in metres. The residual is **report minus vision** in this study, opposite the local video convention. Offsets are fit to the first window (1.3 to 6.7 s), both windows, or held at zero. The scoring window is 9.3 to 14.7 s. The fourth method removes the median initial residual after fitting the initial clock. The whole-window approach sees the event during calibration and serves as a diagnostic only.

| Evaluation condition and method | Control coverage | False response on scored controls | Correct sign and threshold at ±40 m, scored | Mean absolute error at ±40 m |
|---|---:|---:|---:|---:|
| Fresh timestamps, zero correction | 98.0% | 32.6% | 83.5% | 16.83 m |
| Fresh, initial window fit | 96.8% | 39.9% | 80.3% | 19.36 m |
| Fresh, whole window fit | 98.0% | 7.7% | 31.7% | 25.75 m |
| New hidden age, zero correction | 97.9% | 53.5% | 73.6% | 25.62 m |
| New hidden age, initial window fit | 96.3% | 57.5% | 71.2% | 28.79 m |
| Arrival times, initial window fit | 95.1% | 42.1% | 78.3% | 20.92 m |

A response is an absolute estimate of at least 20 m. Controls pool all four magnitudes with different simulation seeds. Both signs are pooled only for the shifted rows. Wrong-track estimates stay in the counts. The CSV also reports wrong-track counts and signed hits divided by all trials. A wrong-track count cannot be subtracted from hits to reconstruct a joint metric. Missing outputs are excluded from the scored columns. The unit of repeated evidence is the recorded view.

A new hidden age of 0.15–0.80 s makes the initial-fit method asymmetric. Among scored shifts it catches 46.8% at +40 m and 95.5% at −40 m. A global fit can hide a real change. Fitting early can also introduce large errors when motion is close to radial or the image centroid is biased. The next check should stratify by angular motion and camera support before setting thresholds. These exploratory methods are separate from the existing [1 Hz monitor](FORWARD_FINAL.md).

### Interim clock check at 650 blocks

The first 650 blocks include the earlier 100. Recompute with `--blocks 650`. Here we restrict both controls and shifts to the 40 m magnitude cell in the evaluation partition, which has 6,500 scheduled trials per sign and method. Rates below use scored trials. These are repeated report sequences on the same ten views.

| Fresh stream | Scored controls | False controls | +40 m signed detection | −40 m signed detection |
|---|---:|---:|---:|---:|
| Raw | 6,377 | 32.1% | 86.7% | 81.2% |
| Initial window | 6,278 | 38.5% | 81.2% | 80.3% |
| Whole window | 6,377 | 7.4% | 32.0% | 30.8% |

With newly hidden age the initial-window rule produced 57.9% false controls, 46.6% positive detections and 95.6% negative detections. Fitting the entire pass lowered the false response rate to 15.3% but left only 13.5% positive detections. A low false rate alone favors procedures that explain an actual displacement as a clock offset. These results concern the original single-track experiment. See the [separate paired camera replay](PIXEL_PAIR.md) for the two-view trials.

Doubling the same evaluation to 1,300 blocks (`--blocks 1300`) left the principal tradeoff intact. The initial-window method scored 12,483 of 13,000 trials with newly hidden age. False controls were 57.8% and signed detections were 46.6% ahead and 95.6% behind. The whole-window method scored 12,737, with 15.6% false controls and 13.6% ahead detection. These are nested simulations. For a different camera geometry and an explicit age measurement assumption, see [two-camera timing sensitivity](ACQUISITION.md#timing-sensitivity).

## How much does the runway help?

In a [separate camera replay](STRIP_MOTION.md) the known runway plane provided a conditional position, velocity and height fit. On centered trajectories 87.5% of ±40 m shifts met the full accuracy and identity check. A gradual sideways movement of 5 m over 14 seconds reduced that fraction to 7.8%. The real panning video still lacks the calibrated orientation needed for this measurement.

In the [two-camera replay](PAIR_MOTION.md), adding a simulated second view 250 m across raised recovery during gradual lateral movement from 7.8% to 86.6%. Both approaches recovered only about 12% when the reported state became stale. This result assumes a second bearing from a model and has not been validated on paired imagery.

The [independently rendered camera test](PIXEL_PAIR.md) now measures eight pairs at KDAB, including the cost of occlusion, cold-front weather and backlighting. Those flights use a fixed circuit. The earlier lateral-drift experiment still needs independent imagery of drifting targets.

The [additional-age experiment](AGE_INTERVAL.md) tests six new jet departure pairs and separates unresolved timing from a clear control. It also checks how often a width constraint suppresses a wrong aircraft type.

The [new Diamond and Boeing replay](TWIN_TRANSFER.md) tests two-camera association, metric wing edges and a causal position estimate. Report age still causes false alarms even on correctly associated aircraft.

### Does early angular motion explain clock errors?

At 2,000 complete blocks we split the ten evaluation views by the angular motion of the tracked image. In each view we fitted a line to the unit sight vectors between 1.3 s inclusive and 6.7 s exclusive. The norm of the slope approximates angular speed in radians per second. We converted to degrees per second and grouped to the nearest 0.01. Type is a simulation reference for the breakdown only. No grouping selected a correction or threshold.

| Camera motion | Views | Early observations per view | Fresh false controls | New hidden age false controls | +40 m signed detection with new age | −40 m signed detection with new age |
|---|---:|---:|---:|---:|---:|---:|
| A320neo, 0.12°/s | 2 | 161–162 | 50.8% | 69.4% | 36.2% | 94.4% |
| A320neo, 0.15°/s | 2 | 159–162 | 49.9% | 72.9% | 32.0% | 95.0% |
| DA62, 0.21°/s | 3 | 161–162 | 36.2% | 54.8% | 48.8% | 96.3% |
| DA62, 0.23°/s | 3 | 161–163 | 24.2% | 41.7% | 61.7% | 96.7% |

The initial-window estimate improved on the faster-moving DA62 views. The A320neo results did not follow that pattern. Camera support was nearly constant, and the types occupied disjoint angular ranges. A single angular cutoff would also select aircraft type in this set. We need additional camera positions with overlapping angular rates before attributing performance to geometry. Fitting the full pass gave just 3.7% false controls on the 0.21°/s DA62 group with new age, with only 3.8% detection of +40 m shifts.

The table uses scored arms at the 40 m magnitude only, including wrong selections. The [full breakdown](metrics/clock_angles_2000.csv) counts each sign separately and sums wrong selections over the three arms. Its 2,000 draws per view are repeated report perturbations. Reproduce with `python -B -m airwatch.clock_angles Results/Recognition/weather/Cadence836 Results/clock Results/angles.csv --blocks 2000`. The [sunset camera tests](LIVE_EXPOSURE.md) use a separate set of optical signals.

## Reproduce and continue

Run from the repository root with the existing research dependencies.

```
python -B -m unittest airwatch.test_flight_alignment
python -B -m airwatch.axle_trials Results/axle.csv
python -B -m airwatch.alignment_run Results/Recognition/weather/Cadence836 Results/clock --until YYYY-MM-DDTHH:MM:SS+00:00 --limit 100
python -B -m airwatch.alignment_report Results/clock Results/clock.csv --blocks 100
```

Replace the timestamp with a future UTC deadline within 12 hours. The second study requires the original hashed Cadence836 optical cache. The public tables can be inspected without those recordings. The alignment worker checks for STOP in the output directory or either of its first two parents. A matching run can resume at the last complete block. Set numerical library thread counts to one for background work.

The first timing study stopped at 2026-12-29 01:19:48 UTC. The first 100 blocks remain frozen. The [final verification](CLOCK_CONCLUSION.md) reproduced the snapshot before comparing cumulative estimates. Further [experiments on the board](TICKETS.md) continue through 2026-12-29 10:47:28 UTC.
