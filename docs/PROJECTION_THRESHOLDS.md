# How much displacement could the first camera detect?

**No tested level met all three reporting criteria consistently through 100 m.** Across both recognition profiles, replacing a fixed image threshold with an other-aircraft calibration reduced false warnings. It also reduced sensitivity to changes in the reported position. A near-perfect response on a subset of visible lateral shifts does not establish a minimum detectable displacement.

[Operating-point plan](PROJECTION_THRESHOLDS_PLAN.md) · [First-camera result](REPORT_PROJECTION.md) · [All 528 groups](metrics/projection_thresholds.csv) · [Calculation](../airwatch/projection_thresholds_study.py)

## What changes with the threshold?

The table uses the Guarded profile, shared clock and the same 11,102 usable windows out of 15,840 per row. The second rule sets a threshold using the higher empirical 99th percentile of unshifted, usable windows from the four other aircraft seeds. The cutoffs varied from 7.04 to 30.17 scaled image units across the five training splits. They were frozen across clock stresses and offsets. These are exploratory development splits.

| Simulated report | Fixed threshold of 5 | Other-seed threshold | Other-seed warnings with a proximity concern |
|---|---:|---:|---:|
| Unchanged | 756 (6.8%) | 189 (1.7%) | 188 |
| 25 m ahead | 1,625 (14.6%) | 190 (1.7%) | 188 |
| 25 m behind | 1,512 (13.6%) | 190 (1.7%) | 189 |
| 25 m right | 11,102 (100%) | 2,954 (26.6%) | 190 |
| 25 m left | 11,074 (99.7%) | 2,982 (26.9%) | 119 |

A proximity concern means at least one participating camera observation was beyond the half-width or eight-pixel tolerance, or the intended reference point lay outside the image. This is a retrospective simulation diagnostic. A registration or anchor error could also cause a concern. For Guarded, 190 windows had a concern under nominal conditions. Of the 189 false warnings under the calibrated rule, **188 involved a concern**. For Silhouette, all 166 calibrated false warnings involved one. The primary analysis includes all of them. Removing these cases using simulator truth would overstate what the detector can do independently.

## Denominators change the interpretation

The [motion audit](PROJECTION_MOTION.md) traced 188 of the 189 calibrated Guarded false warnings to **one recording**. An opening image-only motion requirement withheld three tracks, including that recording. This left 10,350 usable windows and only one new warning for a 25 m forward displacement under the unchanged calibrated cutoffs.

* **Same packet support.** In unshifted conditions at the fixed threshold, Guarded produced 756 warnings compared with 1,762 from Silhouette on their respective supports. Restrict both to the same 7,971 windows with identical usable report masks. Guarded alone warned 195 times and Silhouette alone warned 135 times. The direction of the raw difference reversed. The profiles may select different tracks even with identical packet masks.
* **Equal passage weight.** Weighting nine simulated passages equally reduced Guarded coverage from 70.1% to 63.9%. The fixed false-warning fraction among usable windows rose from 6.8% to 8.7%. Omitting one passage at a time gave 6.7–10.4%. For +25 m forward the response rose from 14.6% to 19.0%, with an omission range of 16.1–22.8%. These are descriptive sensitivities. The nine motions share five aircraft seeds.
* **Large offsets.** The 100 m rightward change left just 7,894 usable Guarded windows of 15,840. A projected report outside the active sensor has no spatial comparison under this rule. Increasing the shift can remove the evidence. A separate loss-of-visibility rule would need independent validation.

The [secondary analysis](PROJECTION_THRESHOLDS_PLAN.md) required ≥90% warnings among usable shifted windows, ≥2/3 usable windows and ≤5% false warnings among usable controls, with coverage and response maintained at every larger tested level. These criteria were declared after inspection of the original fixed-threshold results. None of the 64 combinations of profile, clock, axis, sign and rule met them under pooled or equal-passage weighting. This finding applies to the tested operating points and scenario range. It does not bound physical sensor capability.

## Reproduction and audit

```powershell
python -B -m unittest airwatch.test_projection_thresholds
python -B -m airwatch.projection_thresholds_study Results/report-projection.sqlite Results/projection-thresholds.sqlite Results/projection_thresholds.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

Join private decision records to projection trials by id, clock, axis and shift. Decode alerts and retrospective concerns as 288 bytes ordered by 96 draws then three windows. Use the parent validity mask to distinguish non-alerts from missing decisions. The folds table preserves training membership and the cutoffs. The deletions table preserves omission results. A null limit means no qualifying tested shift. The CSV repeats limits only within that axis, sign, clock, profile and rule. Fractions use the interval [0,1]. Balanced response divides the mean per-passage warning yield by the mean coverage. An independent audit verified all ten training folds, 29,040 decision records, the paired model counts and 528 summary rows.
