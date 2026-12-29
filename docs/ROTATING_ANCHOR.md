# Optical reference corrections under pan, tilt, roll and zoom

**Limiting each 3D correction to 4 m reduced mean absolute displacement error from 3.89 to 2.95 m.** On the same 1,601 optical positions, 24 originally missed by at least 20 m along the runway. Three still did after correction. On the 737 crossing the backward response at −25 m rose from 15 of 619 histories to 107. That remains the most difficult case.

[All 54 groups](metrics/rotating_anchor.csv) · [Reference-point replay](../airwatch/rotating_anchor.py) · [Aggregation](../airwatch/rotating_report.py) · [Measured delivery times](PACED_STEREO.md)

## A matched comparison

Use the [image-only rotation and zoom study](PROJECTIVE_REPLAY.md) with the original optical lock. Recompute associations from the detections, verify the initial identity and include the two-second acquisition buffer. The 6,152 stereo matches include observations before the first eligible reported state. Apply the earlier [frozen offsets](IMAGE_REFERENCE.md#training-and-replay), trained separately for each eye on the other four simulated aircraft seeds. No evaluation-seed exposures contribute to those fits. These are new pixel transformations of previously studied passages. The training split does not create a new independent flight.

Triangulate both the original and corrected image points. Use the full difference, half of it, or limit the length of the 3D difference before fitting motion. A 4 m cap constrained 1,602 of 6,152 changes. It places no limit on the final error. Simulation truth is used for scoring, never to choose the correction. Check the original states, masks and 1 Hz decisions against the parent before accepting comparisons.

| Adjustment | Along MAE | Height MAE | Projected speed MAE | Errors ≥20 m | Displacement MAE | −25 m / +25 m |
|---|---:|---:|---:|---:|---:|---:|
| Original | 3.39 m | 0.31 m | 1.37 m/s | 24 | 3.89 m | 1,562 / 2,761 |
| Full | 2.95 m | 0.34 m | 1.36 m/s | 3 | 3.01 m | 2,063 / 2,387 |
| Half | 3.00 m | 0.32 m | 1.36 m/s | 4 | 3.29 m | 1,820 / 2,602 |
| Cap 1 m | 3.29 m | 0.32 m | 1.37 m/s | 16 | 3.50 m | 1,823 / 2,613 |
| Cap 2 m | 3.24 m | 0.33 m | 1.36 m/s | 5 | 3.29 m | 1,894 / 2,542 |
| Cap 4 m | 2.92 m | 0.33 m | 1.36 m/s | 3 | 2.95 m | 2,012 / 2,451 |

All six variants share the same 1,601 of 1,965 optical states and 2,908 of 3,840 radio histories. Missing optical outcomes comprised 109 before lock, 209 with too few pairs, seven absent exposures and 39 rejected fits. Each recording has 256 simulated 1 Hz histories, with 15% packet loss, up to 800 ms age and independent timing measurements with 70 ms combined uncertainty. This offline table imposes no processing deadline. The reported error is the absolute midpoint of the zero-shift interval, averaged across usable histories.

## Gains and regressions

- Signed displacement bias fell from +3.14 to +1.18 m under the 4 m cap. The weaker direction gained 450 correct calls. The other lost 310. No zero-shift comparison crossed the ±20 m threshold. Unresolved zero-shift outcomes fell from 53 to seven. At ±15 m, inside the threshold, the forward false crossings fell from 372 to 160 and backward crossings rose from zero to four.
- All 20 large errors on the 737 crossing were removed. Its displacement MAE fell from 9.62 to 6.19 m, with a residual bias of +5.75 m. The raised A320neo arrival yielded only 135 of 393 optical states. Its forward response fell from 206 to 108 of 234 histories, while the backward response improved from 42 to 152.
- DA42 along-axis MAE increased from 0.90 to 1.28 m. DA62 increased from 0.89 to 1.65 m. Both had slightly lower radio displacement MAE. Improvement in the final comparison can mask worse optical position estimates.
- Displacement MAE changed from 2.76 to 2.05 m in rain, 3.98 to 3.14 m at midday and 4.87 to 3.59 m at sunset. The same five simulated passages recur in each sky. The two directional response counts are paired tests on each eligible history.

No live settings changed. Picking a training fold by seed is an evaluation procedure. A deployment would need an externally calibrated model and independent validation. The simulator reference point also need not coincide with an operational navigation antenna.

## Reproduce

The [second image cue study](CUE_DIRECTION.md) tests the correction direction against horizontal box centering on both the moving and fixed cameras.

The [receiver-time replay](RECEIPT_CLOCK.md) compares these optical adjustments after accounting for actual stereo completion times and unreported position age.

Use the version 1 rotation archive, the [earlier training archive](BOUNDED_ANCHOR.md) and original rotation detector traces. Keep all three local. The results database preserves recording digest, seed, passage, take, fitted parameters, lens, matched points, support, missing reasons, query times and interval bounds. Join within each take by method plus tick or draw. Distances use metres, speed uses metres per second and image coordinates use pixels. Only the aggregate CSV is public.

```powershell
python -B -m airwatch.rotating_anchor Results/rotation.sqlite Results/points.sqlite Results/rotation Results/rotating.sqlite
python -B -m airwatch.rotating_report Results/rotating.sqlite Results/rotating_anchor.csv
python -B -m unittest airwatch.test_rotating_anchor airwatch.test_paced_stereo
```
