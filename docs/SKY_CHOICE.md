# Choosing a depth calibration from camera A

**First-frame sky color selected the correct lighting preset in all 15 moving-camera tests.** With the robust depth fit this reproduced the 2.55 m average position error and four false warnings from the [known-sky reference](SKY_TRANSFER.md). Changing color balance only at the selector exposed a major weakness. Under the warm perturbation, choosing by normalized color raised false warnings to 86. Keep lighting selection experimental.

[All comparisons](metrics/sky_choice.csv) · [Image features](../airwatch/sky_choice.py) · [Replay](../airwatch/sky_choice_study.py)

## Why the camera matters

The table uses the same 3,676 supported four-report windows of 4,320 in each row. Each cell gives **correct lighting choices out of 15 / false warnings at zero displacement**. The mixture's class is its largest weight. Its depth correction averages all five predictions before the two-second motion fit. The other methods apply a single preset.

| Input to selector | Nearest RGB | Class mean RGB | Normalized RGB | Mixture |
|---|---:|---:|---:|---:|
| Original | 15 / 4 | 15 / 4 | 15 / 4 | 15 / 5 |
| 20% dimmer | 5 / 73 | 5 / 73 | 15 / 4 | 5 / 38 |
| 20% brighter | 4 / 19 | 3 / 59 | 15 / 4 | 3 / 15 |
| Red +10%, blue −10% | 10 / 17 | 10 / 17 | 3 / 86 | 10 / 8 |
| Red −10%, blue +10% | 11 / 4 | 5 / 59 | 6 / 44 | 5 / 14 |

Of the 86 false warnings, 72 were in the sunset group. The robust model pooled across skies gave nine false warnings in the earlier study. On unchanged images, choosing the nearest RGB template gave 3,172 correctly signed forward and 3,251 backward warnings at 25 m. The mixture gave 3,183 forward and 3,212 backward, with 2.62 m mean 3D error.

Only the calibration selector sees the color changes. The detector, correspondence, clock, radio draws and target truth are unchanged. These are stress tests of the selection step. A real sensor's exposure, tone curve or white balance could also change the detector measurements. The class labels are five repeatable simulation presets. Even perfect identification on these pixels provides no field accuracy estimate.

## Split and computation

Decode the first fixed camera A JPEG at one eighth resolution. Take the RGB channel medians over the top 22 rows of 90, excluding the runway region. Perturb decoded channels by the specified multipliers and clip to [0,1]. No camera metadata, signal history, later exposures or target labels enter the predictor. The 55 original decode-plus-descriptor times averaged 1.27 ms locally, excluding disk access, hashing, classification and subsequent depth fitting.

Hold out all cameras, skies and paths of one aircraft seed at a time. Build one average vector per lighting condition for each of the other four seeds using original colors only. Compare nearest of the 20 vectors, nearest of five equally weighted class centroids, and nearest centroid after dividing each vector by its channel sum. Use squared Euclidean distances. The mixture weights are proportional to the reciprocal of the squared unnormalized centroid distance plus 0.000001.

The original fixed-camera grid had 55 images from 11 configurations across five skies. Nearest and centroid RGB classified 55/55 correctly, normalized RGB 52/55. The 15 moving experiments reuse 15 of those same first images. Only camera B undergoes simulated motion. Five moving passages each recur under three skies. All four selectors are exploratory. The second camera, alternate skies, simulated packet draws and perturbations do not increase the independent flight count.

## Reproduce

```powershell
python -B -m unittest airwatch.test_sky_choice
python -B -m airwatch.sky_choice_study Results/sky-transfer.sqlite Results/anchor-depth.sqlite Results/pixel-clock.sqlite Results/grid-fit.sqlite Results/rotating-anchor.sqlite Results/cue-direction.sqlite Results/vectors.sqlite Results/original/manifest.json Results/expanded/manifest.json Results/sky-choice.sqlite Results/sky_choice.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

Each manifest sits beside its private `pair` folder. The study verifies both camera file signatures against the grid. The local v1 archive stores 275 feature vectors, five training folds, 1,100 predictions with class weights and 600 motion trials. Join `trials.original` to the fixed feature id and `trials.id` to the moving take. Unpack state and reason as in [the depth study](ANCHOR_DEPTH.md). The CSV compares each choice to the corresponding known-sky model, using the shared clock without extra target delay. The fixed count in the all-sky rows includes the two additional presets absent from moving shots. Lighting choices repeat across depth models. A separate audit verified fold membership, support, hard-selected states and all 160 summary rows against the archived states and packet schedules.
