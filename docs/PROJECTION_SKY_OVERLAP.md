# Does the same window warn in all five renderings?

**A 25 m rightward shift warned and a 25 m forward shift remained quiet in all five renderings of 878 windows.** This pattern covered 878 of the 894 eligible Guarded windows (98.2%) and 878 of the 3,168 scheduled windows (27.7%). Only three of nine simulated passages contributed eligible windows. The two percentages answer different questions. The first describes decisions on a selected subset. The second counts how often the full schedule yielded that particular comparison.

[Retrospective plan](PROJECTION_SKY_OVERLAP_PLAN.md) · [Earlier counts by setting](PROJECTION_SKY.md) · [Aggregate data](metrics/projection_sky_overlap.csv) · [Calculation](../airwatch/projection_sky_overlap.py) · [Checks](../airwatch/test_projection_sky_overlap.py)

## What survives matching?

Each row below applies one further restriction. Each entry gives windows and, in parentheses, distinct simulated passages. Each scheduled window combines a camera configuration, one report history and one of its three four-receipt blocks. The same 11 configurations and 96 histories per configuration occur under each setting. Repeating a passage in another configuration adds windows but no new flight.

| Requirement across the five settings | Guarded | Silhouette |
|---|---:|---:|
| Scheduled | 3,168 (9) | 3,168 (9) |
| At least two contributing pairs in each | 1,294 (3) | 180 (1) |
| Identical contributing reports | 1,110 (3) | 102 (1) |
| Identical exposure indices for those reports | 914 (3) | 44 (1) |
| Quiet unshifted controls throughout | 894 (3) | 0 (0) |

We kept the original optical selections, the shared timing estimate and the threshold of five. Exposure indices for reports outside the contributing set do not enter the match. The unshifted comparison uses the fourth row. Restricting that comparison to quiet controls would conceal the warnings. For displaced copies we require the fifth row so that a warning is new under the corresponding setting.

## How often did the outcome recur?

The columns give the number of settings with the indicated outcome. Each eligible window appears in one column per row. The last row uses the same window for both displacements and counts only settings in which the rightward copy warned and the forward copy was quiet.

| Outcome | 0 | 1 | 2 | 3 | 4 | 5 | Eligible |
|---|---:|---:|---:|---:|---:|---:|---:|
| Guarded, unshifted warning | 894 | 3 | 2 | 2 | 3 | 10 | 914 |
| Silhouette, unshifted warning | 0 | 0 | 39 | 0 | 0 | 5 | 44 |
| Guarded, 25 m rearward | 892 | 0 | 2 | 0 | 0 | 0 | 894 |
| Guarded, 25 m forward | 878 | 5 | 7 | 0 | 4 | 0 | 894 |
| Guarded, 25 m left | 0 | 0 | 0 | 0 | 0 | 894 | 894 |
| Guarded, 25 m right | 0 | 0 | 0 | 0 | 0 | 894 | 894 |
| Guarded, right warns and forward quiet | 0 | 4 | 0 | 7 | 5 | 878 | 894 |

The earlier forward counts of 4, 6, 4, 11 and 10 sum to 35 warnings. They occurred in just 16 distinct matched windows. Five warned once, seven twice and four in four settings. No forward warning recurred in all five. Both lateral directions warned throughout. Even with this result the five forward totals alone would allow between 11 and 35 windows with at least one forward warning, hence between 859 and 883 with the directional pattern throughout. Matching resolves that interval to 878.

Omitting each of the three represented passages in turn, the conditional proportion with the directional pattern throughout ranged from 97.2% to 99.0%. Each omission removes all configurations of that passage and pools the remaining eligible windows. This range describes sensitivity to those three passages. It supplies no sampling interval for another flight.

Of the 20 matched Guarded windows with an unshifted warning in at least one setting, 10 warned in all five. Those 10 came from one passage. All 44 matched Silhouette windows warned without a displacement in at least two settings. No conditional comparison of displaced Silhouette copies was possible. The aggregate file retains zero bin counts and a blank conditional fraction for this case. It also distinguishes a single passage whose omission empties a comparison from an empty set with no passage to omit.

Matching the contributing reports and times leaves differences in the previous images, optical selection, exposure value and scene. It cannot certify which aircraft the tracker followed. The development passages [overlap the training schedule](TRAINING_PHASE.md). These counts neither isolate a weather effect nor establish performance on a new approach.

## Reproduction

The public test reconciles the six bins with the earlier eligible counts and setting totals for both optical methods. It also checks the directional intersection bounds. The joint counts cannot be reconstructed from the marginal table alone.

~~~powershell
python -B -m unittest airwatch.test_projection_sky airwatch.test_projection_sky_overlap
~~~

With the original private sky archive and its receipt, the read-only calculation verifies the archive and published marginal file against the receipt and writes a fresh aggregate CSV. The two inputs and path labels remain private.

~~~powershell
python -B -m airwatch.projection_sky_overlap Results/sky.sqlite Results/sky.local.json Results/overlap.csv
~~~

The public file uses `bundled` for Silhouette. The `in_0` through `in_5` fields count windows, and `occurrences` counts outcomes across all five settings. The `every_per_schedule` and `every_per_eligible` fields divide `in_5` by their respective denominators. Omission bounds use only nonempty remainders.
