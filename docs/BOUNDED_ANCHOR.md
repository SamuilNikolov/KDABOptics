# Limiting changes to a stereo position

**A 4 m cap reduced Guarded displacement MAE from 3.34 m to 2.58 m.** It improved detection of backward shifts while losing some forward detections. It also made one raised-camera approach worse. The cap remains an experimental option.

[Six-way comparison](metrics/bounded_anchor.csv) · [Reference-point experiment](IMAGE_REFERENCE.md) · [Implementation](../airwatch/bounded_anchor.py)

## Same pixels and timing histories

Use the original and corrected rays from the [aircraft-seed holdout](IMAGE_REFERENCE.md#training-and-replay). Intersect each pair separately. For the vector from the original 3D midpoint to the corrected midpoint, keep its direction and limit its length to 1, 2 or 4 m. Include full and half corrections as controls. Apply this before fitting velocity and position on a trailing two-second window. The cap does not bound the final position error. The estimator receives optical data only. Radio reports enter the later comparison.

At 30 Hz, 5,391 of 17,609 Guarded pairs and 3,666 of 9,049 Silhouette pairs moved more than 4 m under full correction. Maximum movement was 10.25 and 13.31 m respectively. The two original controls had to reproduce all optical positions, velocities, interval bounds, direction calls and evidence counts in the earlier archive. Numerical tolerance was 0.000001 in the respective units.

| Guarded correction | Along MAE (m) | Height MAE (m) | Speed MAE (m/s) | 1 Hz bias (m) | 1 Hz MAE (m) | Calls at −15 / +15 m | Correct at −25 / +25 m | Correct at −40 / +40 m |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Original | 3.68 | 0.35 | 1.78 | +2.59 | 3.34 | 4 / 510 | 3,955 / 7,257 | 7,750 / 7,812 |
| Full | 2.86 | 0.37 | 1.79 | +0.45 | 2.68 | 84 / 186 | 5,600 / 6,083 | 7,805 / 7,808 |
| Half | 3.09 | 0.36 | 1.79 | +1.52 | 2.84 | 29 / 319 | 4,734 / 6,748 | 7,791 / 7,811 |
| 1 m | 3.23 | 0.36 | 1.79 | +1.62 | 2.92 | 10 / 372 | 4,790 / 6,866 | 7,772 / 7,812 |
| 2 m | 3.09 | 0.36 | 1.79 | +1.23 | 2.75 | 12 / 302 | 5,030 / 6,643 | 7,789 / 7,812 |
| 4 m | 2.81 | 0.37 | 1.79 | +0.66 | 2.58 | 36 / 195 | 5,453 / 6,238 | 7,804 / 7,810 |

Optical scores use 4,542 shared 10 Hz checks of 7,205 scheduled. Speed is the component on the runway axis. Radio scores use 7,812 shared histories of 14,080 scheduled. Each history replays 1 Hz reports with timing uncertainty and losses. A direction requires the interval to be entirely at or beyond ±20 m. The ±15 m columns count erroneous threshold crossings in the injected direction. All six methods gave zero direction calls on the unshifted common controls. Some calls were unresolved. The CSV distinguishes withheld, unresolved and unsupported trials.

## Why keep testing

- Of 420 shared raised-arrival histories, the original called 181 backward and 264 forward shifts at 25 m. The 4 m cap recovered 325 and 128. MAE rose from 3.71 to 4.29 m. The 1 m cap yielded 220 and 238 with 3.59 m MAE.
- The 4 m cap reduced crossing MAE from 8.90 to 5.62 m over 811 shared histories. The crossing still produces large errors.
- Silhouette had 2,355 shared optical estimates and 3,842 shared radio histories. Full correction gave 3.35 m MAE against 3.50 m with the 4 m cap and 5.25 m originally.
- Each detector saw 55 recordings from nine simulated passages. The groups reuse geometry and weather. Thousands of timing draws do not represent thousands of flights. This retrospective comparison cannot establish field performance or the cause of a discrepancy.

The [rotating-camera replay](ROTATING_ANCHOR.md) applies these same trained offsets and caps after the second eye rotates and zooms.

## Reproduction and joins

Use the local [frozen and reference-point archives](IMAGE_REFERENCE.md#local-data-and-verification), fresh destinations and one numerical worker thread. Public table checks run without these archives.

```powershell
python -B -m airwatch.bounded_anchor Results/frozen.sqlite Results/points.sqlite Results/bounded.sqlite Results/bounded_anchor.csv
python -B -m airwatch.check_bounded_anchor
python -B -m unittest airwatch.test_bounded_anchor
```

The version 1 database records parent and implementation digests, rule parameters and upstream training metadata. Join `motion` by recording ID and 30 Hz slot. Coordinates are local east, north and up in metres, with the full correction vector and its length. Reconstruct any capped input from these values. The `optical` view adds method and 10 Hz tick, and `radio` adds method and draw. These contain 86,460 and 168,960 scheduled rows respectively. Use seed and start time for a passage, and cohort with take number for recording. Preserve nulls and failure status. The CSV `shared_` columns use this six-way intersection within each detector. Full correction alone had two additional Guarded ticks and six additional histories. Do not add counts across grouping types.
