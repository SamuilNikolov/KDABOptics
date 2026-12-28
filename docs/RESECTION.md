# Calibrating a camera without using the aircraft report

A camera can start from surveyed landmarks, or recover a new orientation and zoom from an earlier calibrated view at the same location. A clouded sky behind an aircraft may support neither method. The distinction matters for the [single real landing](FLIGHT_RESEARCH.md).

We tested the two steps separately. **Surveyed points establish scale and location. Image registration transfers an existing calibration.** Both methods use a rectified pinhole model with a known principal point. Neither uses ADS-B to decide where the camera points. None of these experimental methods is enabled by default in the tower.

## 1. Establish the initial camera

[Survey solver](../airwatch/resection.py) · [Synthetic surveys](../airwatch/resection_trials.py) · [All results](metrics/resection_trials.csv)

With the nominal camera geometry, the short simulated rooftop pair had 3.95 m median absolute along-runway error. We then perturbed the assumed camera B heading by +0.1°, pitch by −0.1°, focal length by +5% and, except for the surveyed-center case, spacing by +1 m. Camera A stayed calibrated. The [earlier one-variable study](CAMERA_GEOMETRY_REPLAY.md) isolates the effects of each change.

| Camera B and landmark condition | Accepted survey draws | Position estimates / baseline | Outside 20 m | Median absolute along error |
|---|---:|---:|---:|---:|
| Uncorrected, one run per take | No check | 161 / 180 | 161 | 153.65 m |
| Fixed, independently surveyed center | 54 / 54 | 540 / 540 | 0 | 3.95 m |
| Fixed but wrong center | 0 / 54 | 0 / 540 | — | — |
| Solve center, angles and focal length | 53 / 54 | 534 / 540 | 0 | 4.02 m |
| Solve with four mislabeled fit points | 52 / 54 | 522 / 540 | 0 | 4.10 m |
| Solve with 5 px bias confined to fit points | 0 / 54 | 0 / 540 | — | — |
| Solve with the same bias on fit and check points | 53 / 54 | 534 / 540 | 515 | 29.65 m |

**Check points must be independently measured.** With a shared 5 px bias the median check RMS was 0.745 px, the same as with clean data. The check looked good while most positions were wrong. With all landmarks around one depth, even the wrong fixed center passed 54 of 54 draws. The free-center solver rejected that layout. A narrow strip of landmarks or 1.5 px measurement noise also led to complete withholding on this test.

The 180 supported epochs come from 18 of 20 simultaneous takes. Another 268 epochs from 25 of 29 sequential pairs appear separately in the CSV. A baseline epoch requires the original fast optical selection, a valid exact-time fit and a successful dual-view proximity audit. We reused the same pixels and scoring epochs for every calibration. Each corrected condition has three survey draws per take. Withheld draws are counted before fitting the aircraft. Further losses arise from failed triangulation or motion fits. These are repeated observations of a small number of paths.

The landmarks here are **synthetic correspondences**, generated independently of the aircraft at ranges from 450 to 2,050 m. Each camera gets 24 fit and 12 check locations with 3 cm coordinate noise and 0.35 px image noise per component unless varied. The test neither locates these points in the rendered scenery nor establishes that they exist on site.

### Local command

Use a rough camera in the existing cropped rectilinear field format. Supply a CSV with columns `id,split,east_m,north_m,up_m,x_px,y_px`. Each row specifies one unique stationary landmark in the same local ENU frame and a pixel in the cropped image. Use `fit` or `check` for the split. Include at least eight fit and four independent check points, distributed horizontally and vertically. Use references at several depths when estimating the center. Retain the default fixed center if it was independently surveyed.

```powershell
python -B -m airwatch.resection rough.json survey.csv calibrated.json --move
```

The local nonlinear solve allows a small rotation correction, a log focal-length change within ±0.25 and, with `--move`, up to 20 m of movement per ENU component. It refines a robust fit on inliers within 2.5 px. At least eight and 65% of the fit points must survive. Check RMS must be at most 1.5 px and the worst check at most 3 px. Check points never tune the camera. A rejection exits with status 2 without writing a camera. Accepted outputs require new filenames. An approximate starting position and lens remain necessary.

## 2. Transfer a known camera between images

[Feature matches](metrics/reference_trials.csv) · [Treeline matches](metrics/skyline_trials.csv) · [Experiment](../airwatch/reference_trials.py)

```powershell
python -B -m airwatch.register_frame calibrated.json reference.png target.png updated.json --method auto
```

The two images must share a fixed optical center. Use a calibrated, rectified reference at the correct resolution. The methods assume approximately fixed principal point and square pixels. Translation, electronic stabilization, lens distortion changes and rolling shutter are unmodeled. These masks are specific to the current airport views. Review the supposed static regions before transferring to another camera.

- **Features** matches SIFT descriptors above and below the runway strip, using a mutual ratio test. Spatial bins reserve unseen checks before estimating a robust similarity on the fit points. A pinhole rotation and focal correction then use the surviving training correspondences. Held-out matches need spread, at least 75% agreement within 2 px and median error at most 1 px. The reported full check RMS includes outliers.
- **Skyline** finds downward intensity edges between 12% and 41% of image height. A shift and scale search initializes a rotation and focal-length fit. Held-out reference sectors must agree in **vertical edge height** at the predicted horizontal coordinates, including 75% support within 2 px. This one-dimensional test can fail on flat or repetitive backgrounds. The method needs no 3D depth for a fixed-center rotation.
- **Flow** tracks reference corners in the top 28% and bottom 38% using forward and reverse pyramidal Lucas–Kanade. It requires a round trip within 0.75 px before fitting and an independent spatial check. Each update starts from the original keyframe. It requires equal image sizes.
- **Auto** selects the skyline when the reference passes its own contrast, coverage, relief and consistency checks. Otherwise it selects flow. It retains that choice through subsequent rejections. A rejected image cannot silently reuse the previous camera.

For the first image test we reserved one daylight and one sunset template and registered the other 18 takes, three ways each. The targets included unchanged images and two known fixed-center transforms of opposite sign with 8% focal change, 0.18° horizontal, 0.05° vertical and 0.25° roll components. The features method accepted 37 of 54 targets. It rejected every rain target and every changed backlit target. The skyline method accepted 54 of 54. These scenes contain a distinctive tree boundary, and some repeated backgrounds are effectively identical. The apparent success led to a broader moving-camera test below.

## 3. What the online landing actually supports

We applied the [background screen](../airwatch/registration_screen.py) to 21 samples from seconds 4–24 of the early approach, using 960 × 540 frames and excluding aircraft candidate centers within the detection rectangle expanded on each side by 12% plus 8 px. The upper search band had **zero usable contrast columns** outside that exclusion in every sample. Across 20 successive one-second pairs, at most 12 mutual descriptor matches survived. The two image sets need at least 12 fit and 12 check matches before any geometric filtering.

No camera calibration was accepted or inferred from that screen. The clip cannot provide an independently checked camera pose through these early views. Visible runway paint much later supports a short local estimate. Continuing that estimate back through changing pan and zoom remains an assumption. This is why the camera and archived report can disagree by 99 m without establishing an aircraft navigation error.

## 4. Recovering pan, roll and zoom through a sequence

[Dynamic replay](../airwatch/skyline_dynamic.py) · [Skyline](metrics/skyline_dynamic.csv) · [Optical flow](metrics/flow_dynamic.csv) · [Automatic choice](metrics/auto_dynamic.csv)

Across 29 sequential simulated pairs, the automatic selector with causal 10 Hz updates retained **253 of 268 previously usable aircraft positions**. Six estimates exceeded 20 m of along-runway error. The uncorrected camera produced 183 usable positions, of which 90 exceeded 20 m. The automatic selector was designed after examining individual trajectories. This is a development result.

| Camera B policy | Usable positions | Outside 20 m | Median absolute along error | Median absolute along speed error | Median absolute change from original |
|---|---:|---:|---:|---:|---:|
| Original fixed camera | 268 | 6 | 1.87 m | 1.17 m/s | 0.00 m |
| Moved, original calibration | 183 | 90 | 19.67 m | 16.04 m/s | 20.01 m |
| Skyline every exposure | 155 | 0 | 0.99 m | 0.76 m/s | 0.02 m |
| Flow, predict from 10 Hz | 221 | 6 | 1.95 m | 1.49 m/s | 0.14 m |
| Automatic, hold at 10 Hz | 254 | 7 | 2.32 m | 1.47 m/s | 1.04 m |
| Automatic, predict from 10 Hz | 253 | 6 | 1.91 m | 1.22 m/s | 0.10 m |
| Automatic, interpolate between 10 Hz updates | 254 | 7 | 1.87 m | 1.15 m/s | 0.04 m |

Each median covers the estimates that survived that method. The skyline-only method lost entire scenes without a distinctive edge in the upper search band. The data do not support comparing those medians as if they covered identical samples. The 268 starting estimates themselves come from **348 scheduled epochs**. The predictive method therefore retained 72.7% of the original schedule. These are position errors against simulator truth without injected ADS-B shifts.

| Weather | Baseline positions | Predictive estimates | Outside 20 m | 90th percentile absolute along error |
|---|---:|---:|---:|---:|
| Backlight | 53 | 48 | 1 | 6.42 m |
| Rain | 64 | 60 | 3 | 13.21 m |
| High noon | 80 | 75 | 1 | 9.87 m |
| Sunset | 36 | 35 | 1 | 15.55 m |
| Three cloud decks | 35 | 35 | 0 | 7.39 m |

### Experiment boundaries

- The original, known camera B at slot zero provides the reference. Camera A stays fixed. We apply an exact pinhole homography to B's grayscale frames about the optical center, with sinusoidal local rotation components of amplitudes 0.28°, 0.065° and 0.205° and a ±10.5% focal variation. This models pure rotation and zoom. The algorithm does not receive the motion parameters.
- The replay transforms existing detected aircraft anchors by the same homography and discards out-of-frame points. It re-estimates the camera from image content and recomputes stereo position and velocity. It does **not** redetect the aircraft after resampling, solve for a moving camera center or measure recognition during the zoom. Templates are from the same simulator pass. Backgrounds are unusually repeatable. The search bands can include moving objects when composition changes.
- Frames from seconds 1 through 14 supply the camera updates. Aircraft scoring uses the same supported epochs as KD-387. Every-exposure skyline updates found a match on 4,915 of 11,311 frames. Automatic selection at 10 Hz accepted 3,574 of 3,789 attempted updates and rejected all 405 mirrored controls. Mirroring is a coarse negative control. It cannot establish the rejection rate on plausible nearby backgrounds.
- Holding the last camera lasts only until the next scheduled update. Prediction estimates angular rate and focal slope from the last two adjacent updates. Interpolation uses the next update and needs up to two additional 30 Hz frame intervals. Missing required updates withhold the ray. Causality here concerns exposure order. It does not include the time needed to process and deliver a frame.
- On the development laptop, automatic registration took a median 15.8 ms and p95 20.4 ms per sampled image with single-thread OpenCV, excluding decoding, image synthesis, template initialization, detection and downstream analysis. The timing fields describe the measured registration pass reused by the policies in each CSV, including the controls. Full real-time tower performance with registration remains unmeasured.

The [complete replay](MOVING_REPLAY.md) now reruns detection, stereo association and simulated 1 Hz comparisons on the resampled images. Its lower coverage shows the cost of including the detector.

## Reproduction

The checker needs only the public aggregate CSVs and the Python standard library. Regeneration uses the existing project environment, the same 29 sequential and 20 simultaneous private replay directories, matched detector tracks and saved camera images. Preserve take directory names for survey seeds. Choose new output files. The unmodified KD-387 results were regenerated byte-for-byte after factoring out the shared scorer.

```powershell
python -B airwatch/check_resection.py
python -B -m unittest airwatch.test_resection airwatch.test_reference_transfer airwatch.test_background_flow
$pairs = Get-ChildItem Results/PixelPair/pair,Results/LivePairs -Directory | Sort-Object FullName | Select-Object -ExpandProperty FullName
python -B -m airwatch.resection_trials Results/survey.csv @pairs
python -B -m airwatch.reference_trials Results/LivePairs Results/features.csv
python -B -m airwatch.reference_trials Results/LivePairs Results/skyline.csv --skyline
python -B -m airwatch.skyline_dynamic Results/PixelPair/pair Results/sequence.csv
python -B -m airwatch.skyline_dynamic Results/PixelPair/pair Results/flow.csv --flow
python -B -m airwatch.skyline_dynamic Results/PixelPair/pair Results/automatic.csv --auto
```
