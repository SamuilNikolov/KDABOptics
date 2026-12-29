# KDAB stereo tracking through camera rotation and zoom

**With the second camera rotating and zooming, the image-only similarity fit recovered 1,601 of 1,965 scheduled 3D positions.** The centered scale estimator recovered none. Among the 2,895 radio histories that both the similarity fit and the exact transform could compare, their mean absolute displacement errors were 3.849 m and 3.849 m. The test still had a large directional imbalance, concentrated on the 737 crossing.

[Pixel registration](metrics/projective_frames.csv) · [Optical states and type votes](metrics/projective_positions.csv) · [1 Hz comparisons](metrics/projective_radio.csv) · [Simulation and detection](../airwatch/projective_replay.py) · [Independent scoring](../airwatch/projective_audit.py)

## Reprocess the camera images

Replay the five [KDAB passages](DIGITAL_ZOOM.md) in cold-front rain, midday and sunset. Each recording has 480 scheduled stereo exposures at 30 Hz and 1,280 by 720 pixels. In 31 of 7,200 slots the original cameras lacked a common exposure. Keep those failures in every arm. Reuse the same first-eye detections. Warp the second-eye image before detection using the [pinhole rotation](SCALE_CHALLENGE.md#can-a-similarity-approximate-a-rotating-camera) and the 1× to 1.25× zoom ramp. The camera center stays fixed. The ramp begins at 3 seconds, holds from 6 to 10 seconds and ends at 13 seconds. Roll amplitude is 0.37°. The other rotation amplitudes are 3.5 and 6 divided by the focal length in pixels, in radians.

For each recording, compare an exact transform supplied by the simulator, a centered scale estimate and a four-parameter fit of scale, roll and translation from images. Rotate execution order across recordings. The estimators see the reference image, principal point and incoming pixels. The similarity solver holds out every third reference corner to check optical flow. Independently, score the worst error over a 14 by 14 grid in the central 75% of each dimension against the known projection. The transforms and scoring information are stripped from the observations given to stereo association.

| Transform | Estimates / 7,169 | Within 1 px | Over 3 px | 95th percentile grid maximum | Worst |
|---|---:|---:|---:|---:|---:|
| Exact | 7,169 | 7,169 | 0 | 0 | 0 |
| Scale alone | 1,067 | 43 | 967 | 13.00 px | 18.37 px |
| Similarity | 7,169 | 7,169 | 0 | 0.086 px | 0.432 px |

The scale solver withheld 6,102 fits. Conditional on returning an estimate it was often wrong, too. The similarity model was developed on related resampling challenges. The images are synthetic and the transform has no parallax or moving camera center. Native lens movement, autofocus, changing distortion, rain on the lens and field synchronization remain open tests.

## Does subpixel registration recover the aircraft?

The table uses the [guarded replacement rule](ZOOM_RECOVERY.md#two-ways-to-recover) for all rows. The aggregates also include the original lock and unguarded replacement. The guard made no replacements for similarity and returned the same states as its original lock. It did help the exact transform after the zoom. Small differences in resampled appearance can change detections and track survival. Extra coverage does not imply better geometry.

| Camera input | 3D states | Hold / 600 | Along MAE | Height MAE | Projected speed MAE | Usable 1 Hz / 3,840 |
|---|---:|---:|---:|---:|---:|---:|
| Fixed control | 1,600 | 519 | 3.29 m | 0.29 m | 1.35 m/s | 2,888 |
| Exact transform | 1,581 | 504 | 3.35 m | 0.30 m | 1.35 m/s | 2,895 |
| Scale alone | 0 | 0 | — | — | — | 0 |
| Similarity | 1,601 | 519 | 3.39 m | 0.31 m | 1.37 m/s | 2,908 |

On the same 1,581 supported states the along-axis errors were 3.349 m for similarity and 3.355 m for the exact transform. Of the 20 additional similarity estimates, one missed by at least 20 m. Across all 1,601 the 95th percentile absolute along-axis error was 15.94 m, with 24 errors of at least 20 m. The raised A320neo arrival supplied only 7 of 131 states in rain and 4 at sunset. In all three skies together the DA42 and DA62 supplied 372 and 367 of 393 respectively.

Of 1,601 supported states, 1,085 had a correct type vote, 79 a wrong one and 437 no vote. **Every wrong vote came from one sunset 737 crossing.** The fixed control had 26 wrong votes and 431 abstentions. A subpixel background alignment does not establish accurate type recognition.

## Compare with a simulated 1 Hz feed

Use 256 repeated timing and noise draws per recording, 15% packet loss and delays up to 0.8 s. Simulated independent timing readings limit exposure error to 20 ms and age error to 50 ms. Require three eligible observations in each of the early and late windows. Classify on the late median interval against ±20 m. Count all emitted comparisons, retaining a separate flag for any outside optical support. The similarity guard yielded none outside support.

| Sky | Usable / 1,280 | Zero-shift unresolved | −25 m detected | +25 m detected | Displacement MAE |
|---|---:|---:|---:|---:|---:|
| Cold front | 890 | 0 | 538 | 846 | 2.76 m |
| Midday | 1,110 | 30 | 593 | 1,025 | 3.98 m |
| Sunset | 908 | 23 | 431 | 890 | 4.87 m |
| All | 2,908 | 53 | 1,562 | 2,761 | 3.89 m |

The zero-shift runs produced no directional calls. Among the usable histories, 2,855 and 2,908 supported the expected directions at −40 and +40 m. The 737 crossing alone contributed 619 usable histories with a +9.58 m mean signed zero-shift error. Just 15 detected −25 m and 610 detected +25 m. These histories reuse five aircraft passages and their sky variants. The observed imbalance, timing assumptions and unobserved 932 histories preclude a field detection or false alarm claim. The displacement test does not identify its cause.

## Cost and reproduction

The [delivery replay](STEREO_BUDGET.md) adds first-eye and grouping costs and tests finite deadlines. Extrapolation recovered timing coverage but also filled explicit track failures with large errors.

Similarity registration took 7.87 ms at the median and 9.21 ms at the 95th percentile. The second eye, including registration, rectification and detection, took 21.01 and 29.64 ms. At 30 Hz, 54 exposures took longer than one frame and 83 exceeded a frame including any backlog. This excludes rendering, simulation of the perturbation, decoding, the first eye, grouping and delivery. Results are from local, offscreen replays with one numerical thread and OpenCV seed 442.

Use the [KD-431 archive](DIGITAL_ZOOM.md), fixed controls, raw camera inputs and a future UTC deadline. The first command resumes completed jobs only after validating the input plan. Use fresh outputs for the second and third commands.

```powershell
python -B -m airwatch.projective_replay Results/zoom.sqlite Results/fixed Results/Original/pair Results/NewWeather/pair Results/rotation --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m airwatch.projective_audit Results/zoom.sqlite Results/fixed Results/rotation Results/rotation.sqlite
python -B -m airwatch.projective_summary Results/rotation.sqlite Results/rotation-summary
python -B -m unittest airwatch.test_projective_audit
```

The local version 1 database holds the parent metadata, detector settings, code fingerprints, calibration, source digests and randomization. Join by recording digest and mode, then slot for exposures, tick for optical states and draw for comparisons. Use the methods table to separate registration and association. The fixed control is replayed and compared against the parent decisions. The 23,580 states and 46,080 histories include unavailable outcomes. Paired, lost and gained columns compare against the exact transform with the same association policy. Retain the private manifest, media, traces, per-recording results and sidecars locally.
