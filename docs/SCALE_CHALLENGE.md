# When a camera changes more than zoom

**A two-pixel horizontal shift and one-pixel vertical shift broke the centered-scale method on every sampled image.** It still issued a transform on 330 of 372 images. A four-parameter fit for scale, horizontal and vertical movement and roll kept the worst of nine point errors under one pixel on all 1,860 synthetic image variants. These are image alignment measurements on archived Unreal footage. They do not measure position accuracy, false alerts or live throughput.

[Initial controls](metrics/scale_challenge.csv) · [Four-parameter fit](metrics/similarity.csv) · [Estimator](../airwatch/scale_similarity.py) · [Earlier centered-scale replay](ZOOM_RECOVERY.md)

## Paired challenge

Use the second camera from six other configurations in backlight and three-layer clouds. The configurations include two views of the same departure. There are 12 recordings of five paths. These views and weather combinations differ from the 15-recording zoom experiment. They have been used elsewhere in the project.

Use the calibrated first exposure as reference. Select 31 later images per recording at half-second intervals. Draw a magnification uniformly between 0.94 and 1.28 and independent direction signs. Apply all five changes to the same source image at that magnification. The local store records all input transforms, seeds and outcomes. No motion schedule, aircraft identity, target points or reports reach the estimators.

| Perturbation | Centered within 1 px / issued | General within 1 px / issued | Similarity within 1 px / issued | Similarity p95 worst error |
|---|---:|---:|---:|---:|
| Centered zoom | 372 / 372 | 234 / 242 | 372 / 372 | 0.084 px |
| Zoom pivot offset by 12 and 6 px | 103 / 338 | 232 / 238 | 372 / 372 | 0.089 px |
| Image offset by 2 and 1 px | 0 / 330 | 235 / 243 | 372 / 372 | 0.086 px |
| Roll of 0.4° | 0 / 277 | 239 / 244 | 372 / 372 | 0.100 px |
| Image offset by 6 and 3 px | 0 / 64 | 237 / 243 | 372 / 372 | 0.097 px |

Each row has 372 opportunities. For each issued estimate map a 3 by 3 grid spanning the central 75% of width and height into the changed image. Take the maximum Euclidean difference from the injected mapping. A value within one pixel requires all nine points to pass. Some mappings can put a grid point beyond the sensor boundary. This scores the mapping, without claiming content at those points.

The [single-scale estimator](../airwatch/center_scale.py) implicitly attributes some movement to a focal change. Under the smaller image shift, 325 estimates had a maximum error above three pixels. The general calibrated-camera solver returned fewer estimates but none exceeded three pixels on this grid. It fits the skyline or static structures to a single reference, without intervening temporal predictions.

## Four-parameter fit

After seeing the centered method fail on this challenge, we built the similarity method and replayed the **same images**. Find up to 180 corners near the center of the reference. Set every third reference feature aside before tracking. Coarsely undo zoom with the strongest radial patch correlation. Match the remaining transformed image against the reference using forward and backward optical flow. Exclude inconsistent tracks and robustly fit the correction on the fitting points. Require horizontal spread and check agreement on the excluded features before accepting a mapping. These features share the same image and initial coarse scale. They do not constitute an independent test set.

The maximum observed error was 0.321 px. The 95th percentile solver cost varied from 9.95 to 10.16 ms across perturbations versus 2.58 to 2.65 ms for centered scale and 21.18 to 22.12 ms for general registration. Timings exclude initialization, decoding, grayscale conversion, generation of the perturbation and downstream inference. The estimator was measured separately on the laptop, so timing differences are approximate.

The generated transforms lie exactly within the similarity model. Native lens changes, projective camera rotation, rolling shutter, physical camera movement and moving foregrounds may invalidate that assumption. The next experiment applies the full pinhole transform for pan, tilt, roll and changing focal length before running the detector again. The tower still uses its existing defaults.

## Can a similarity approximate a rotating camera?

Before rerunning the detector, compute the ideal mapping for the planned projective replay. Rotate the optical axes of the second camera while applying the earlier digital zoom profile. The largest roll is 0.37°. The two remaining angular amplitudes are 3.5 and 6 divided by nominal focal length in pixels, in radians. The mapping uses a pinhole with a stationary camera center.

Fit by least squares on nine exact pixel correspondences and check 196 different points in the central crop. Over 7,200 planned exposures, including repeats across skies and any absent frames, the [ideal similarity](metrics/projective_bound.csv) kept its largest check error at 0.024 px. A centered scale fit reached 10.43 px and passed the one-pixel check at just 45 slots. Both use exact geometric correspondences. They quantify the approximation under these small rotations and narrow lenses. They give no guarantee of finding the correct matches in an image.

Run `python -B -m airwatch.projective_bound Results/zoom.sqlite Results/fixed Results/ideal.sqlite Results/projective_bound.csv` with the KD-431 database. The local store retains the fitted matrices, input references and scheduled slots. Geometry contains no measured aircraft locations or timing decisions.

The [full stereo replay](PROJECTIVE_REPLAY.md) measures the difference between exact correspondences and the actual image estimates, including the effects on detection and 1 Hz decisions.

## Reproduction

Use the verified [fixed-control grid](FIXED_CONTROLS.md), fresh local paths and one numerical thread. The challenge stores the exact matrices, and the second pass checks that the original images and runtime still match before scoring. Both support a UTC deadline through `--until` and additional `--stop-dir` locations.

```powershell
python -B -m airwatch.scale_challenge Results/fixed Results/Original/pair Results/NewWeather/pair Results/challenge.sqlite Results/scale_challenge.csv
python -B -m airwatch.similarity_audit Results/challenge.sqlite Results/Original/pair Results/NewWeather/pair Results/similarity.sqlite Results/similarity.csv
python -B -m unittest airwatch.test_scale_challenge airwatch.test_scale_similarity
```

Join the two version 1 stores by recording digest, slot and scenario. Each has the parent fingerprints, configuration, sky, seed, method outcomes and timing in seconds. Errors use input pixels. In the first table `shared` requires both original solvers. In the second it requires all three. Gains and losses count changes in the one-pixel test over the entire schedule, including transitions to or from a missing output. Keep the original media, camera records and per-image data local.
