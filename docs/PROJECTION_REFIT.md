# Calibration changes the response even on identical observations

**After screening the test tracks, changing only the training selection raised the 25 m rightward response from 26.7% to 94.5% on exactly the same 10,350 usable windows.** The number of false warnings rose from one to 149. A 25 m forward shift still triggered warnings on only 5.5% of usable windows. Calibration affects both sensitivity and false warnings.

[Plan committed before refitting](PROJECTION_REFIT_PLAN.md) · [1,056 aggregate groups](metrics/projection_refit.csv) · [Calculations](../airwatch/projection_refit.py) · [Archive builder](../airwatch/projection_refit_study.py) · [Original motion audit](PROJECTION_MOTION.md)

## Two independent choices

We fitted the same 99th-percentile cutoff on usable, unshifted comparisons from the other four simulated aircraft seeds. The training choice was whether to require discernible image motion during the opening two seconds. At evaluation the same optical requirement could independently be enabled or disabled. All 20 fits retained data from four training seeds. No target reports or simulator positions entered the motion check. The thresholds used simulated reports during calibration.

Each row describes Guarded with shared timing, with 15,840 scheduled windows per treatment. The final two columns count windows that newly warned compared with an unshifted control using identical packets. The first and third rows reproduce the earlier replay.

| Training | Test | Usable | False warnings | +25 m forward | +25 m right | New forward | New right |
|---|---|---:|---:|---:|---:|---:|---:|
| Original | Original | 11,102 | 189 | 190 | 2,954 | 1 | 2,765 |
| Motion | Original | 11,102 | 337 | 757 | 10,521 | 435 | 10,184 |
| Original | Motion | 10,350 | 1 | 2 | 2,764 | 1 | 2,763 |
| Motion | Motion | 10,350 | 149 | 569 | 9,777 | 435 | 9,628 |

With motion screening in both stages, only **65.3%** of scheduled windows supported a comparison. The rightward warning fraction was 61.7% of all scheduled windows and the forward fraction was 3.6%. The unshifted warning fraction among usable windows was 1.44%. Giving each passage equal weight lowered coverage to 60.3% and raised that unshifted fraction to 1.91%. The nine passages share five aircraft seeds. These percentages summarize this development set.

## Why a single track matters

The same weak-motion Guarded recording contributed to four of the original calibration folds. Leaving just that recording out of each of those folds reduced the cutoff by 11.87–22.47 scaled image units. A high quantile can move abruptly when a single recording supplies many repeated extreme windows. The optical rule withheld two shorter tracks as well. The comparison below deletes each contributing recording in turn, without selecting a threshold based on deletion results.

| Profile and training selection | Cutoff range over five fits | Median cutoff | Eligible single-recording deletions | Largest absolute cutoff movement |
|---|---:|---:|---:|---:|
| Guarded original | 7.04–30.17 | 19.27 | 160 | 22.47 |
| Guarded motion | 6.39–7.70 | 6.83 | 148 | 0.35 |
| Silhouette original | 38.18–43.86 | 42.21 | 160 | 20.72 |
| Silhouette motion | 6.10–31.01 | 28.17 | 144 | 23.84 |

All 612 deletions preserved all four training seeds. Each recording can contribute to four folds. The maximum movement increased for Silhouette. With both screens, Silhouette produced 380 unshifted and 1,696 rightward warnings on 10,179 usable windows. The apparent stability of Guarded does not establish that motion screening generalizes across detectors.

## Timing still changes the direction of errors

For Guarded screened at both stages, an additional hidden 100 ms of target age reduced newly triggered forward warnings from 435 to 333 and increased newly triggered backward warnings from 290 to 426. With receipt time alone, a forward shift actually reduced the raw warning count from 279 to 191, introducing 70 warnings and clearing 158 on matching reports. These comparisons use +25 m forward and −25 m backward. The model cannot infer a unique cause of an along-track discrepancy.

These are exploratory results after previous inspection of these same recordings. The training and test aircraft are disjoint within each fold, but the development decisions are shared. The original fixed-threshold endpoint remains primary. A prospective test needs new aircraft passages and frozen settings.

## Reproduce

```powershell
python -B -m unittest airwatch.test_projection_refit
python -B -m airwatch.projection_refit_study Results/report-projection.sqlite Results/projection-thresholds-checked.sqlite Results/projection-motion.sqlite Results/projection-refit.sqlite Results/projection_refit.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

Replay needs the three private parent archives, fresh output names and a future UTC deadline. The local archive retains memberships, omissions, fits and aligned outcomes in parent draw and window order. For each window, rejection by the test selection takes precedence over missing scores, followed by missing calibration, a quiet result or a warning. A missing calibration never borrows a cutoff from the held aircraft.

In the public CSV, `paired`, `gained` and `cleared` compare each shift with the same rule's nominal control on identical masks. `common`, `refit_added` and `refit_removed` compare each rule with original training while fixing test selection and shift. Coverage and yield divide available windows and warnings respectively by scheduled windows. Response divides warnings by available windows. Balanced response divides the mean passage yield by mean passage coverage, including passages with zero support. Fit statistics repeat within each profile and training selection. An independent audit reconstructed all 20 cutoffs, 612 deletions, 16,727,040 window outcomes and 1,056 aggregate rows and checked the original-training results against the published motion table.
