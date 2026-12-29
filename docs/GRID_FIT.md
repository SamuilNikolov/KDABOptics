# What happens at the endpoints of a two-second optical fit?

**Subtracting exposure indices before converting to seconds restored seven optical states. Two of those new states were more than 30 m off.** Keep the timing convention explicit in future comparisons. Counting the extra outputs as an accuracy gain would be misleading.

[All matched comparisons](metrics/grid_fit.csv) · [Slot-based fit](../airwatch/grid_fit.py) · [Audit](../airwatch/grid_fit_study.py) · [Original quality tests](FIT_QUALITY.md)

## Two rounding effects

At 30 Hz, the first slot of a full two-second window is exactly 60 exposures behind the query. Computing `72/30 - 132/30` in floating point produces a value just below −2. The older fit could drop this valid point. A second effect occurs when the freshest match is exactly three slots old. For example, `84/30 - 87/30` falls just below −0.1 and the original fit rejects the whole window.

The new helper forms differences in integer slots, then divides by 30. All other rules are fixed, including acquisition, support, maximum age, scatter, speed, climb and the 4 m capped point correction. The scope is a known 30 Hz exposure grid. An irregular timestamp stream requires its original times.

| Image pipeline | Attempted | Originally supported | Omitted oldest slot | Shared positions changed | Added states | Largest shared shift |
|---|---:|---:|---:|---:|---:|---:|
| Silhouette fixed | 2,421 | 2,355 | 145 | 145 | 3 | 0.419 m |
| Guarded fixed | 4,746 | 4,542 | 292 | 290 | 4 | 0.447 m |
| Guarded moving | 1,640 | 1,601 | 104 | 103 | 0 | 0.293 m |

Of 16,375 scheduled queries, 8,807 reached fitting. The remaining acquisition, image and sparsity outcomes stayed fixed. Of 541 omitted first points, 538 occurred on supported queries. No shared estimate moved by a metre or more. The count of shared errors of at least 20 m stayed at 78. The 10 m scatter decision never changed on shared states, though at least one of the other quality checks changed on 80.

All seven added states had their most recent observation exactly three slots before the query. The four Guarded additions had 3D errors of 1.07–11.98 m. The three Silhouette additions had errors of 2.65, 32.98 and 40.41 m. All seven passed the 10 m scatter test. The largest two came from raised views in backlight and at sunset. The updated count is 8,505 supported with 80 large errors. No previous archive or live estimator was overwritten.

## Reproduce

```powershell
python -B -m airwatch.grid_fit_study Results/cue-direction.sqlite Results/vectors.sqlite Results/grid-fit.sqlite Results/grid_fit.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_grid_fit
```

Use the [optical vector study](MOTION_VECTORS.md) and its frozen input. The local version 1 archive matches by take ID and tick. It preserves the original grouping keys, source links and hashes, slot indices, old and new statuses and quality bit masks, new ENU states in metres and metres per second, signed vector scores and changes in position and velocity norm. The bit order is in metadata. A NULL omission flag indicates no fit attempt. The CSV reports errors only on shared successful states and counts new support separately. A change requires a position difference over one micrometre. Check `results` locally for the error distribution of additional states. Each query shares inputs with neighboring windows and the moving views reuse part of the fixed source set.
