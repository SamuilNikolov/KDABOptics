# Do two optical points agree on which way to move?

**Agreement helped the two Diamond tracks but weakened the radio comparison overall.** The best mean optical position came from blending two image points. Keeping the original 4 m cap gave the lowest discrepancy error on each of the three comparison sets.

[Matched results](metrics/cue_direction.csv) · [Point corrections](../airwatch/cue_direction.py) · [Aggregation](../airwatch/cue_report.py) · [Original experiment](ROTATING_ANCHOR.md)

## Frozen comparisons

Keep the original stereo identities and acquisition time. Use the original 3D point and the learned per-eye offset from the other four aircraft seeds. Limit the resulting vector to 4 m. For a second cue, replace just the horizontal coordinate in each eye with the detected box center, then intersect the rays. These cues use the same imagery and detections. Neither is an independent measurement of the aircraft's navigation reference.

Compare seven rules before the causal two-second motion fit. The two along-runway corrections agreed in sign on 4,805 of 6,152 moving-camera pairs and 14,045 of 17,609 fixed Guarded pairs. A correction within 0.00000001 m of zero counts as no direction.

| Moving second camera, Guarded | Along MAE (m) | Vertical MAE (m) | Speed MAE (m/s) | Displacement MAE (m) | −25 / +25 m calls |
|---|---:|---:|---:|---:|---:|
| Original | 3.361 | 0.305 | 1.349 | 3.888 | 1,562 / 2,761 |
| Capped offset | 2.890 | 0.330 | 1.342 | 2.947 | 2,012 / 2,451 |
| Box center x | 2.905 | 0.299 | 1.248 | 3.510 | 2,011 / 2,412 |
| Capped offset only on sign agreement | 2.864 | 0.329 | 1.325 | 3.114 | 1,963 / 2,505 |
| Also limit to smaller along-axis change | 2.818 | 0.323 | 1.316 | 3.259 | 1,885 / 2,560 |
| Apply the smaller change only on that axis | 2.818 | 0.305 | 1.316 | 3.259 | 1,885 / 2,560 |
| Average capped offset and box-center result | 2.783 | 0.306 | 1.268 | 3.169 | 2,044 / 2,428 |

The seven methods shared 1,600 of 1,965 optical checks and 2,908 of 3,840 simulated radio histories. The horizontal center method dropped one difficult raised-arrival tick. The original and capped methods still had 24 and three errors of at least 20 m over their own 1,601 checks, compared with 23 and two on the common set. Speed is the runway component. Radio error is the absolute midpoint of the time-aligned zero-shift interval. Directional calls require the whole interval beyond ±20 m. These offline comparisons use the same simulated 1 Hz timing and packet loss as the previous study.

For the DA42 and DA62 the smaller correction reduced along-axis error from 1.28 and 1.65 m under the cap to 0.90 and 1.04 m. Their original errors were 0.90 and 0.89 m. On the 737 crossing this change increased displacement error from 6.19 to 7.58 m. An aircraft-specific choice based on those labels would leak the answer into the evaluation.

## Transfer to fixed cameras

| Recording set | Common positions / histories | Capped position / displacement MAE | Blend position / displacement MAE |
|---|---:|---:|---:|
| Guarded, all 55 | 4,541 / 7,812 | 2.81 / 2.58 m | 2.63 / 2.73 m |
| Guarded, 40 without a rotation replay | 3,067 / 5,135 | 2.76 / 2.34 m | 2.54 / 2.43 m |
| Silhouette, all 55 | 2,355 / 3,842 | 4.57 / 3.50 m | 4.45 / 3.52 m |

The 15 moving-camera inputs are transformed copies of 15 of the 55 fixed-camera recordings. The 40 remaining recordings still reuse simulated aircraft and passages. Each detector sees the same 55 captures. Do not add denominators or count weather variants, transformed views or 256 timing draws as independent flights. No live defaults changed.

## Reproduction

```powershell
python -B -m airwatch.cue_direction Results/bounded.sqlite Results/rotating.sqlite Results/frozen.sqlite Results/points.sqlite Results/rotation.sqlite Results/cues.sqlite
python -B -m airwatch.cue_report Results/cues.sqlite Results/cue_direction.csv
python -B -m unittest airwatch.test_cue_direction
```

The private version 1 study verifies each reconstructed raw point, both baseline state and interval streams and all fixed horizontal-center controls. It stores 32,810 image pairs, 114,625 optical outcomes and 224,000 radio outcomes. The `cues` table contains the original 3D point, uncapped learned vector and alternate absolute point in metres. The scalar learned change is after capping. Join by rig and original ID to the parent, by ID and slot for paired rays, and by ID and tick or draw across methods. Preserve the source digest and group by seed and passage. Missing optical and radio results retain their reasons in `optical` and `radio`. The aggregate `also_rotated` subset is defined by source overlap.
