# Where to put the optical reference point

Follow-up experiment on [limiting each position correction in metres](BOUNDED_ANCHOR.md).

**A small change in the reference point on the aircraft reduced the 1 Hz displacement MAE from 3.34 to 2.68 m on 7,812 shared Guarded histories.** The worst direction at 25 m improved from 3,955 to 5,600 correct calls. The opposite direction fell from 7,257 to 6,083. A more flexible regression caused 53 false directions at zero shift. No live settings changed.

[Matched decisions and position errors](metrics/anchor_comparison.csv) · [Image errors by camera](metrics/anchor_pixels.csv) · [Signed-error diagnosis](DIRECTIONAL_ERROR.md) · [Image-only corrections](../airwatch/anchor_offsets.py)

## Hold the stereo association fixed

The original tracks were selected by image motion. Replay each pair of detector traces in order, including the buffered matches at acquisition. Freeze the selected identities, matched detections, first eligible slot and observed frames. Then change the image coordinate used for the two rays. This is a test of position estimation conditional on the original association. A new point used for tracking could also change which aircraft is selected.

The 55 recordings per detector cover nine simulated passages and five skies. Guarded selected a track in 50 recordings, Silhouette in 25. A recording contributes 131 scheduled optical checks and 256 repeated radio histories, including failures. The common comparison uses the same ticks or histories supported by all seven arms within a detector.

| Guarded image point | Along MAE (m) | Height MAE (m) | Speed MAE (m/s) | Displacement MAE (m) | False at zero | Correct −25 m | Correct +25 m |
|---|---:|---:|---:|---:|---:|---:|---:|
| Original anchor | 3.68 | 0.35 | 1.79 | 3.34 | 0 | 3,955 | 7,257 |
| Box center | 2.87 | 2.76 | 1.79 | 3.06 | 0 | 5,390 | 6,130 |
| Box center x, original y | 2.69 | 0.35 | 1.73 | 2.94 | 0 | 5,183 | 6,356 |
| Learned constant offset | 2.86 | 0.37 | 1.79 | 2.68 | 0 | 5,600 | 6,083 |
| Ridge regression | 3.68 | 0.28 | 1.83 | 4.02 | 53 | 5,278 | 6,426 |
| Horizontal ridge only | 3.66 | 0.35 | 1.85 | 4.03 | 53 | 5,187 | 6,518 |
| Projected simulation origin, diagnostic only | 0.31 | 0.05 | 0.94 | 2.00 | 0 | 5,959 | 5,997 |

The first three columns use 4,541 shared positions of 7,205 scheduled. The remaining columns use 7,812 shared histories of 14,080 scheduled. Errors are on the simulated runway axis except height. Optical bias uses estimate minus truth. Radio bias uses time-aligned report minus estimate. The decision threshold stays at 20 m. Direction counts for ±15 m in the CSV are calls made **inside** that threshold.

The learned constant reduced false threshold crossings at +15 m from 510 to 186, while −15 m crossings rose from four to 84. At −40 and +40 m the original recovered 7,750 and 7,812 directions. The constant recovered 7,805 and 7,808. Silhouette's corresponding mean absolute displacement error fell from 5.25 to 3.35 m on 3,842 shared histories.

### Why a single average is insufficient

On the simulated 737 crossing, the constant reduced displacement MAE from 8.90 to 5.54 m. On the raised arrival, it increased MAE from 3.71 to 5.73 m and reduced correct +25 m calls from 264 to 47 on the same 420 histories. All 53 ridge false directions came from two recordings of the same crossing. Better vertical accuracy did not imply better along-track accuracy.

Using the exact projected simulation origin bypasses detector reference-point errors. It still leaves 2.00 m of displacement MAE on this conditional comparison with the original report errors and motion model. It is an analysis control and cannot run on a real image. The origin is the simulator's state reference point. An aircraft's visible center and the physical location of its navigation antenna can differ.

## Training and replay

- For each detector and camera, hold out all records sharing the evaluation aircraft seed. Each fold trains on the other four seeds, with equal weight by seed, passage within seed, recording within passage and usable exposure within recording. There are 20 fits. The target correction is the difference between projected aircraft origin and anchor in pixels, divided by box width and height. Only training labels enter those fits.
- The constant uses the weighted mean correction. Ridge adds the centered, standardized offsets from anchor to center in units of box size, log width and height, and anchor displacement from the principal point in focal-length units. Ridge penalty is 0.05 and correction components are clipped to a quarter of the respective box dimension. Each evaluation uses only image measurements and lens parameters with the selected fold. No report position, shift or timing variable enters the fit. Holding out the seed is a research split and requires a predefined fold.
- Retain all 30 Hz matched points including the two-second acquisition buffer. Use the original two-ray validity checks and the original causal fit with at least 24 valid points over the trailing two seconds. Preserve missing images and avoid retroactive estimates before optical selection. Reuse the original report draws, losses, timestamp readings and velocity correction. Check the original positions, velocities, support masks and 1 Hz interval endpoints before accepting results.
- This is a retrospective comparison on previously analyzed captures, with shared weather recipes and camera layouts. Labels and calibration come from the synthetic scene. This does not establish field accuracy, attribution to spoofing, or independent error probabilities.

## Local data and verification

```powershell
python -B -m airwatch.frozen_pairs Results/grid.sqlite Results/Matched.sqlite Results/MatchedModels Results/Weather.sqlite Results/WeatherModels Results/frozen.sqlite
python -B -m airwatch.anchor_study Results/frozen.sqlite Results/Matched.sqlite Results/Weather.sqlite Results/points.sqlite
python -B -m airwatch.anchor_comparison Results/points.sqlite Results/anchor_comparison.csv Results/anchor_pixels.csv
python -B -m airwatch.check_anchor_comparison
python -B -m unittest airwatch.test_anchor_comparison
```

Start with the [matched source archives](WEATHER_LAYOUT.md) and fresh output paths. The local version 1 input store keeps 52,800 exposure opportunities, 26,658 stereo pairs, source digests, camera calibration, optical selection times and projected targets in a separate table. Join on recording ID, 30 Hz slot and eye. The replay store contains the fitted parameters, 186,606 ray comparisons, 100,870 optical checks and 197,120 1 Hz trials. Join to the input by its recorded digest and recording ID. The output keys add method and either slot, 10 Hz tick or draw. A 10 Hz tick corresponds to slot 45 plus three times the tick. The shift-specific decisions follow from the saved interval endpoints. Null estimates and explicit failure reasons preserve the denominator.

Public tables omit identifiers. The `shared_` columns use the seven-way intersection. Plain columns describe each method's own support. The pixel table counts 30 Hz matched pairs before the motion fit. The grouping columns overlap, so do not sum across grouping types.
