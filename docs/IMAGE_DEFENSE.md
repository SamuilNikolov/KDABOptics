# Screening clock errors with unshifted controls

When a 600 ms timestamp jump coincided with 100 ms jitter, a learned screen lowered false calls from **66 to 6 in 14,400 controls** compared with the [fixed 600 ms guard](IMAGE_GUARD.md). Supported shifts fell from 6,570 to 6,175 in 28,800 shifted histories. Only 579 of those histories gave a supported distance within 5 m. Clock errors still dominated the estimated distance.

[Measurements](metrics/pulse/image_defense.csv) · [Paired changes from the fixed 600 ms guard](metrics/pulse/image_defense_pairs.csv) · [Coefficients and thresholds](metrics/pulse/image_defense.json)

The [timestamp source study](IMAGE_PROXY.md) tests what happens if a provider occasionally substitutes pulse or API time.

## Local example

```powershell
python -m airwatch.image_defense_stream --demo -100
python -m airwatch.image_defense_stream --demo -70
python -m airwatch.image_defense_stream --demo 0 --clock-step 0.9
python -m airwatch.image_defense_stream --demo -100 --clock-step 0.6
```

The first command accepts the −100 m shift. The next two withhold a genuine −70 m shift and a false −63 m estimate caused by timing alone. In the last example the true −100 m shift appears as −142 m and is accepted. Never interpret the score margin as a distance or a probability of spoofing. The [interval](IMAGE_BAND.md) can also miss the true displacement.

Without a demo, supply the same [ordered local frame and position events](IMAGE_SPARSE.md). The reader labels the first candidate `discrepancy` or `indeterminate` and returns null if there was no candidate. Each comparison uses the previous timestamped report and its frozen camera match. There is no future correction or second attempt. Defaults are `--method learned --cal external --budget strict` in this experimental reader only.

## Comparing the rules

The table uses half the position measurement timestamps, 100 ms jitter and an abrupt ±600 ms step. Simulated position age, changes in velocity bias and packet loss remain present. Each row uses 14,400 controls, 14,400 forward shifts and 14,400 backward shifts. Shift counts below combine the two directions. The first three rows are fixed comparisons. Subsequent rows use external calibration, except where noted.

| Screen | False controls | Supported shifts | Within 5 m | Wrong calls on shifted histories |
|---|---:|---:|---:|---:|
| Original protected detector | 866 | 8,323 | 817 | 306 |
| Fixed 600 ms with padding | 66 | 6,570 | 626 | 26 |
| Fixed 900 ms with padding | 0 | 4,720 | 451 | 1 |
| Robust point margin | 15 | 4,852 | 391 | 1 |
| Motion margin | 16 | 5,320 | 476 | 6 |
| Motion margin scaled by uncertainty | 10 | 5,768 | 541 | 7 |
| Weaker of projected camera and motion margins | 9 | 4,638 | 432 | 6 |
| Learned logistic screen | 6 | 6,175 | 579 | 5 |
| Scaled motion plus 0.25 × learned score | 6 | 5,804 | 554 | 6 |
| Learned, local calibration | 5 | 6,093 | 573 | 5 |
| Learned, wider budget | 79 | 7,312 | 694 | 36 |

Support requires a verified first call with the actual and estimated signed displacements both exceeding 10 m in the correct direction and a quiet paired control. Within 5 m adds an absolute error test. A wrong call fails the track, direction or 10 m test. It does not count a correct call disqualified by a noisy control.

Compared with the fixed 600 ms guard, the external strict learned screen reduced false controls by **0.42 ± 0.11 percentage points**. It lost 512 forward and 579 backward supported calls while gaining 344 and 352. Net changes were −1.17 ± 0.25 / −1.58 ± 0.16 points. The counts include changes in whether the paired control stayed quiet. Standard errors are paired over ten blocks of 16 timing seeds.

## What breaks

The following rows all use the same learned screen with strict external calibration. The original detector and distance weighting are frozen. Nominal jitter is 50 ms.

| Measurement clock | False controls | Supported forward / backward | Within 5 m forward / backward | Mean error on supported calls (m) |
|---|---:|---:|---:|---:|
| All timestamps available | 0 | 3,748 / 4,258 | 2,510 / 2,864 | 4.45 / 4.54 |
| Half available | 0 | 2,485 / 2,677 | 1,470 / 1,568 | 5.53 / 5.58 |
| Half, 300 ms step | 1 | 2,495 / 2,861 | 496 / 591 | 12.66 / 12.59 |
| Half, 600 ms step | 1 | 2,745 / 3,177 | 328 / 392 | 24.73 / 24.10 |
| Half, 600 ms step and 100 ms jitter | 6 | 2,890 / 3,285 | 254 / 325 | 25.77 / 25.24 |
| Half, 900 ms step | 194 | 2,964 / 3,488 | 243 / 297 | 39.57 / 38.02 |

The 900 ms step exceeds the calibration conditions. There the fixed 900 ms guard had 11 false controls and 5,296 supported shifts. The learned screen kept more shifts but gave substantially more false calls. A larger error can push more true shifts across the decision threshold while corrupting their magnitude. Under the 600 ms step with 100 ms jitter, none of 7,200 shifted histories in the 10–25 m band yielded a supported distance within 5 m. The model is unsuitable for precise ranging under an unresolved clock fault.

## How the thresholds were chosen

The learned screen fits ridge logistic regression on 27,457 initial candidates from the fit views, with 725 negative examples. It predicts whether the first candidate matches the right visual track with a correct signed shift beyond 10 m. Its features are local residuals, timing sensitivity, projected geometry and the prior [distance estimator](IMAGE_WEIGHT.md) inputs. It sees no absolute timestamp, clip ID, simulator identity or true clock condition. The statistical rules subtract 600 ms of reported speed from the relevant magnitude above 10 m. Scaled rules account for 100 ms timing variability. The learned margin uses the raw logit.

Calibration takes the worst unshifted score per history across eight clock conditions. Strict and wide cutoffs allow 0.1% and 0.5% of calibration histories respectively. The external thresholds used 8 and 40 of 8,064 controls on 14 training views. The local thresholds used 14 and 72 of 14,400 controls on the ten test views with different timing seeds. Test seeds 891000–891159 are disjoint from both. These are synthetic control budgets. They give no field guarantee. Reusing clips measures timing variability, not generalization to a new camera.

## Reproduction

Use the local fit, calibration and [890000 control panel](IMAGE_GUARD.md) archives and fresh output paths.

```powershell
$r = "Results/Recognition/weather"
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.image_geometry_trials "$r/Cadence836" "$d" --panel defense891000x160 --until $until
python -m airwatch.image_defense "$d" "$d/image_defense.json"
python -m airwatch.image_defense_results "$d" "$d/image_defense.csv" "$d/image_defense_pairs.csv" --model "$d/image_defense.json"
python -m airwatch.image_defense_stream --check "$d"
python -m airwatch.image_defense_stream --check "$d" --source reset --method hybrid --cal local --count 2
python -m airwatch.image_defense_stream --check "$d" --source extreme --count 2
python -m unittest airwatch.test_image_defense
```

On 27 December 2026 UTC, generation ran 07:21:46–07:22:57, fitting and calibration overlapped 07:22:26–07:22:39, evaluation ran 07:23:04–07:23:18 and sequential verification 07:24:05–07:24:29. The three checks replayed 2,160 histories of up to 16 simulated seconds. Decisions, release times and screen results matched the batch output. Maximum differences were below 0.000001 for both score and distance in metres. Report processing p95 ranged from 0.45 to 0.62 ms, excluding rendering, detector inference, frame ingestion and I/O.
