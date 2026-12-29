# How much does optical calibration depend on knowing the sky?

**The robust calibration gave four false warnings with the correct sky, nine with a pooled model and 80 when using the backlight calibration everywhere.** Of those 80, 72 occurred at sunset. The calibration trained on backlit scenes is not a reliable substitute for a sunset calibration in this simulation.

[Full transfer grid](metrics/sky_transfer.csv) · [Replay](../airwatch/sky_transfer_study.py) · [Calibration and training split](ANCHOR_DEPTH.md) · [Sensitivity to individual passages](DEPTH_GROUPS.md)

## Same rotating and zooming observations

Five simulated passages have three rendered sky variants each. For each observation, compare the robust regression fitted to all skies with each of the five separate sky models. The median variant combines the five predicted depth corrections for each measured point before fitting velocity. Two training presets, backlight and three cloud decks, have no matching moving test sky.

| Calibration | 3D states | Mean 3D error | Errors ≥20 m | False at 0 m | Correct +25 m | Correct −25 m |
|---|---:|---:|---:|---:|---:|---:|
| Previous 4 m cap | 1,601 | 3.04 m | 3 | 11 | 3,138 | 3,214 |
| Known simulator sky | 1,600 | 2.55 m | 3 | 4 | 3,172 | 3,251 |
| Pooled training | 1,601 | 2.92 m | 3 | 9 | 3,065 | 3,274 |
| Median over sky models | 1,599 | 2.75 m | 2 | 16 | 3,190 | 3,184 |
| Always midday | 1,600 | 2.74 m | 3 | 8 | 3,205 | 3,175 |
| Always cold front | 1,600 | 2.80 m | 3 | 16 | 3,244 | 3,136 |
| Always sunset | 1,601 | 3.37 m | 2 | 17 | 2,774 | 3,430 |
| Always backlight | 1,600 | 4.19 m | 33 | 80 | 3,070 | 3,040 |
| Always three decks | 1,600 | 3.35 m | 33 | 59 | 3,253 | 3,044 |

The 3D errors use each method's available estimates out of 1,965. Paired values are in the CSV. The radio results use the [shared timing estimate](PIXEL_CLOCK.md) without extra target delay. Every row has 3,676 available windows of 4,320. Windows can contain different usable packets. These are repeated schedules. Results do not estimate an operational false-alarm rate.

With the simpler mean model, prior knowledge of the sky gave five false warnings. A pooled mean gave eight, and a median across the five separate calibrations gave 14. A lower average position error alone did not guarantee a better discrepancy comparison. Automatically choosing a model from the image requires a separate experiment. The tower still uses its previous settings.

## Repeat and verify

```powershell
python -B -m airwatch.sky_transfer_study Results/anchor-depth.sqlite Results/pixel-clock.sqlite Results/grid-fit.sqlite Results/rotating-anchor.sqlite Results/cue-direction.sqlite Results/vectors.sqlite Results/sky-transfer.sqlite Results/sky_transfer.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_sky_transfer
```

Each model was already fitted on the other four aircraft seeds. No additional training uses the moving test images. Join the 240 local v1 trials to the depth study by take number. Decode state and reason using the same formats. The known and pooled choices reproduce their parent states exactly. A separate check reconciled all 64 aggregate rows and verified that using the matching fixed preset reproduces the known-sky positions on each take.
