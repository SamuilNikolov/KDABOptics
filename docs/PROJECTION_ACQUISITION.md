# Which comparisons disappeared during initial aircraft selection?

**At sunset, the initial Guarded selection retained 45.3% of the usable analytical windows but only 2.4% of the new forward warnings.** The corresponding fraction of new rightward warnings was 48.2%. The denominator for each percentage comes from a calculation with ideal image points. The measurements themselves remain missing wherever the tracker failed.

[Analysis plan](PROJECTION_ACQUISITION_PLAN.md) · [Aggregate data](metrics/projection_acquisition.csv) · [Calculation](../airwatch/projection_acquisition.py) · [Replay](../airwatch/projection_acquisition_study.py) · [Tests](../airwatch/test_projection_acquisition.py)

## Five calculations on the same reports

The [noon and sunset comparison](PROJECTION_SKY.md) showed that most noon forward warnings had no usable sunset counterpart. To examine which opportunities were lost, we started with the projected simulator origin at the nearest allowed 30 Hz exposure. This analytical calculation kept the simulated 1 Hz report errors, packet loss, estimated delay, camera geometry and threshold. We then applied the recorded selection decisions, timing and measurements in order. Each setting has 3,168 scheduled windows.

| Step | Image points and schedule | Guarded usable | Control warnings | New 25 m forward | New 25 m right |
|---|---|---:|---:|---:|---:|
| A | Exact projected origin on the planned schedule | 15,575 | 1,115 | 1,660 | 14,460 |
| B | A restricted to recordings with a selected track | 11,315 | 563 | 832 | 10,752 |
| C | B restricted to the contributing reports of the tracker | 11,102 | 557 | 828 | 10,545 |
| D | C with the exposure indices chosen by the tracker | 11,102 | 557 | 828 | 10,545 |
| E | D with the measured image point | 11,102 | 756 | 920 | 10,346 |

A repeats the same 11 geometries and packet histories five times to allow direct comparisons with B–E. Only E represents the original optical measurements. B uses the selection decision for the recording as a whole. It assumes an exact image point on each scheduled exposure following selection. D reproduces the [reference substitution](PROJECTION_ANCHORS.md). A new warning at each step requires a quiet control at that same step using identical reports.

Among the 15,840 scheduled windows, 265 were unusable even at A. Initial track selection removed 4,260 more. The [earlier accounting](PROJECTION_SUPPORT.md) attributed 4,320 windows to ties because it checked selection before packet loss. Sixty of these would also have failed on the ideal schedule. Applying the actual membership removed 213 more windows and changed the contributing packets in another 264. From C to D no Guarded warning changed at these displacements. From D to E, 126 forward warnings appeared and 34 disappeared. The net increase of 92 cannot be interpreted as better sensitivity since the same substitution increased unshifted warnings by 199.

## Selection by rendered condition

For each condition, step A gave 3,115 usable windows, 223 unshifted warnings, 332 new forward warnings and 2,892 new rightward warnings. All displacements below are 25 m. Percentages in the first three columns use the corresponding A counts.

| Guarded setting | Usable retained at B | Forward retained at B | Right retained at B | New forward at D | New forward at E |
|---|---:|---:|---:|---:|---:|
| Noon | 2,547 (81.8%) | 242 (72.9%) | 2,396 (82.8%) | 242 | 264 |
| Backlight | 1,695 (54.4%) | 8 (2.4%) | 1,674 (57.9%) | 4 | 10 |
| Cold front | 3,115 (100%) | 332 (100%) | 2,892 (100%) | 332 | 353 |
| Sunset | 1,411 (45.3%) | 8 (2.4%) | 1,394 (48.2%) | 8 | 17 |
| Layered clouds | 2,547 (81.8%) | 242 (72.9%) | 2,396 (82.8%) | 242 | 276 |

At sunset, five of the 17 measured new forward warnings coincided with the 332 analytical ones. In backlight none of the ten did. In backlight the measured image point also introduced 200 unshifted warnings and cleared four relative to D. These comparisons concern the measured score and its control. They provide no independent aircraft identification.

At sunset and in backlight the selection step removed 324 new forward warnings. The largest loss for a single camera configuration was 90. Giving each of nine passages equal weight, the decrease was 12.50 percentage points per scheduled window in each setting. Omitting one passage gave decreases of 10.16–14.06 points. Omitting one aircraft seed gave 8.68–16.07 points. At noon a single camera configuration accounted for all 90 lost forward warnings. The omission ranges describe sensitivity to the sampled passages.

With Silhouette in the cold-front setting, the initial selection retained 285 usable windows and 86 new forward warnings in the reference calculation. Applying the observed packet membership left 184 and 41. At E all 184 unshifted windows warned, leaving no quiet controls. A conditional response fraction cannot be estimated there.

## Implication for the rooftop trial

Record the number of eligible passages independently of whether a track was selected. Preserve the unsuccessful starts, exposure history and the geometry of the passage wherever an independent reference permits. An overall fraction of usable images does not describe the fraction of forward discrepancies observable in a given camera. The association between selection and the analytical response here could reflect a combination of aircraft, viewing direction, distance, exposure and background. The ordered substitution cannot isolate their individual effects. The missing images provide no measured detector response.

## Reproduction and checks

```powershell
python -B -m unittest airwatch.test_projection_acquisition
python -B -m airwatch.projection_acquisition_study Results/sky.sqlite Results/report-projection.sqlite Results/pixel-clock.sqlite Results/projection-anchors.sqlite Results/vectors.sqlite Results/acquisition.sqlite Results/projection_acquisition.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

Supply the five private archives and new output paths. The replay verifies identical planned measurements for the same configuration in every rendering and profile. It checks that selected packets form nested subsets and verifies the last two stages against the archived reference and measured decisions. All planned reference points were in the image. Each displaced copy used the same packets as its control. The local archive retains exposure indices, missing reasons, masks, residual vectors, calls and links to the parent observations.

In the CSV, `event` means unshifted warning or new displaced warning. `previous` refers to the preceding step, with A serving as its own baseline. `lost_event` counts prior events removed by loss of support. The `packet_` columns count transitions on changed packet sets among usable windows. The `same_` columns count transitions on identical packets. The retention columns compare with A throughout. The `coverage_` changes refer to usable windows. Omission columns use scheduled windows, with equal passage weights for passage and seed omissions and pooled counts for configuration omissions.

An independent calculation used trajectory interpolation, explicit pinhole coordinates, nearest eligible exposures, squared residuals and set differences. It checked all 792,000 stage decisions including unavailable outcomes and 13,000 aggregate fields in 250 rows. The maximum absolute difference in a finite scaled residual component was below 0.000000001.
