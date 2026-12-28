# Can a second survey catch a bad camera update?

**It helped when its errors were independent.** On the simulated short rooftop pair, changing the assumed heading and focal length of one camera at once produced 1,535 false directions on 2,269 eligible unshifted histories. Checking and, when necessary, refitting the camera reduced this to three on 2,176. However, giving both sets of control points the same five-pixel labeling mistake produced **1,563 false directions on 2,138 histories**. The third test matters as much as the improvement.

[Optical measurements](metrics/survey_optics.csv) · [1 Hz outcomes](metrics/survey_radio.csv) · [Matched transitions](metrics/survey_transitions.csv) · [Template and mount checks](TEMPLATE_CHALLENGE.md)

## Camera policy

The [original calibration sweep](POSE_CONFOUNDS.md) included the correct camera in the list of hypotheses. Here the three changed camera geometries are outside the new list. The [test harness](../airwatch/survey_trials.py) changes the assumed geometry of camera B while keeping the original detections from simulated images. No aircraft position, aircraft type or radio message enters the camera fit. This is a test of metadata errors. The [template experiment](TEMPLATE_CHALLENGE.md) also changes image content.

1. At the opening and again at 8 s, generate 24 synthetic landmark correspondences for fitting and 12 for checking the [pose and focal solution](RESECTION.md). Approximate ranges span 450–2,050 m. Independent Gaussian perturbations have standard deviations of 3 cm per world coordinate and 0.35 px per image coordinate. A separate draw supplies 12 more marks for the decision. The same draws are reused across camera treatments. The points are projected geometric inputs. No algorithm had to find these marks in a photograph.
2. The [new rule](../airwatch/survey_gate.py) first tests the incoming camera against the extra 12 marks. It keeps the camera when the marks cover the view, the magnitude of their average displacement vector is at most 0.50 px, RMS error is at most 1.50 px and the largest residual is at most 3 px. Otherwise it tests the refitted camera with the same criteria and withholds if neither passes. The extra marks select between options and do not enter the fit. They are not an independent final accuracy evaluation.
3. The detector sees no new image data. Recompute stereo association, track selection, position and speed. No opening calibration means no track. Failure at 8 s stops late results while preserving earlier observations. Only after fitting does the experiment compare each supporting detection to simulator truth on its original pixel grid.
4. Use the [two-window comparison](POSE_CONFOUNDS.md) with ten nominal 1 Hz reports, 15% independent loss, correlated 3 m position noise, ±0.5 s of camera clock uncertainty, report ages of 0–800 ms and a **hypothetical** position-time channel with shared bias and ±50 ms jitter. The age intervals do not include camera uncertainty. Positive means the report is ahead along the runway. An entire interval beyond a 20 m boundary produces a direction. A straddling interval is unresolved.

## Simultaneous short-baseline pair

Each row has 5,120 scheduled histories across 20 captures of two trajectories. The timing draws repeat across views of the same subject. These counts should not be interpreted as independent field trials. Counts for the injected shifts are correct directions on the same eligible set as the unshifted control.

| Camera and policy | Usable | False directions | Inside ±20 m | Unresolved | Correct −40 m | Correct +40 m |
|---|---:|---:|---:|---:|---:|---:|
| Correct camera, unchanged | 2,262 | 3 | 2,170 | 89 | 2,237 | 2,195 |
| Late drift, unchanged | 2,269 | 1,535 | 567 | 167 | 2,269 | 567 |
| Late drift, small neighborhood | 2,143 | 1,381 | 390 | 372 | 2,143 | 390 |
| Late drift, refit at both times | 2,125 | 3 | 2,046 | 76 | 2,094 | 2,077 |
| Late drift, verified | 2,176 | 3 | 2,086 | 87 | 2,150 | 2,112 |
| Mixed error from start, unchanged | 687 | 621 | 16 | 50 | 687 | 16 |
| Mixed error from start, verified | 1,903 | 3 | 1,832 | 68 | 1,872 | 1,863 |
| Principal point change, unchanged | 2,165 | 1,746 | 158 | 261 | 2,165 | 158 |
| Principal point change, verified | 2,176 | 3 | 2,085 | 88 | 2,150 | 2,111 |

The drift changes heading by −0.02° and focal length by −0.75% at 8 s. The mixed error uses +0.025° heading, −0.75% focal length and +0.60 m spacing from the start. The principal point moves by (+6, −4) pixels in the late metadata. The solver keeps the principal point fixed. A successful result can arise from compensating changes in other parameters. It does not prove that the true principal point was recovered.

The small neighborhood includes the supplied camera and ten single-parameter perturbations. Heading varies by ±0.002°, focal length by ±0.1% or spacing by ±0.10 m. Heading and focal variation can start immediately or at 8 s. A consistent answer requires the same track and a direction that holds across every candidate. This fails when all candidates share much of the same error.

### Where the false directions went

A fall in false directions could just mean the method stopped reporting. The [matched replay](../airwatch/survey_transitions.py) tracked every timing history through both decisions, with no replacement of missing cases.

| Initially false on a healthy control | Initially false | Now inside | Now unresolved | Now unavailable | Still false |
|---|---:|---:|---:|---:|---:|
| Late drift | 1,535 | 1,383 | 63 | 88 | 1 |
| Mixed error | 621 | 566 | 26 | 27 | 2 |
| Principal point change | 1,746 | 1,579 | 63 | 103 | 1 |
| Late drift with 0.75 px bias in first survey | 1,535 | 174 | 23 | 1,336 | 2 |
| Late drift with 5 px bias in both surveys | 1,535 | 0 | 6 | 129 | 1,400 |

For late drift, 90.1% of the original false directions became clear. Two previously clear histories acquired new false directions, so there were three false directions after checking. The change also cost sensitivity in one direction. Of 2,269 originally correct backward 40 m calls, 2,140 stayed correct, two went inside the band, 24 became unresolved and 103 were unavailable. Ten other histories became correct. Forward 40 m recognition increased from 567 to 2,112 across the full schedule.

## When the checks share an error

All three following tests use the same late drift. Adding a horizontal 0.75 px labeling bias to the first survey left only 202 of 5,120 histories usable after verification. A 5 px bias led to withholding every late comparison. Using that same 5 px error on the additional points instead allowed 19 of 20 late cameras to pass, with 77 of 171 returned positions missing the along coordinate by over 20 m. Fifteen takes generated false directions.

In the 29 separately [registered camera replays](MOVING_REPLAY.md), the drift itself produced zero false directions in 4,077 eligible histories. Verification gave zero in 3,863. With the shared 5 px bias, 13 of 215 positions exceeded 20 m error but no false direction was emitted on 3,840 eligible histories. A change test can miss a persistent location error. Flight paths and geometry differ from the short pair, so neither set predicts performance on another rooftop.

## Input files

The offline command takes one rough rectified camera field in the project's existing format, a ground landmark CSV, a second independent control CSV and a **new** output filename. Use the same exact header in both CSVs.

```csv
id,split,east_m,north_m,up_m,x_px,y_px
```

Use distinct point IDs and locations across files. Mark the fit rows `fit` and the validation rows `check`. Every row of the extra control file must be `check`. The parser rejects repeated IDs, identical 3D coordinates or repeated pixel pairs across sets. It cannot tell whether two people copied the same survey offset or whether the same image transform affected all labels. Supply measurements in one local east, north, up coordinate system with the actual image crop and pixel convention. Repeating the same annotations under new names is insufficient.

```powershell
python -B -m airwatch.survey_gate rough.json survey.csv controls.csv reviewed.json
```

A veto exits with status 2 and writes no new camera. A successful camera still needs external validation, particularly of the optical center and timing. These thresholds were selected for the test rig and have not been calibrated on a physical installation. Nothing here enables a live alert.

## Reproduction

The public checker verifies aggregate partitions, cross-references nominal cases and requires every row and column of each transition matrix to match the original reported and verified counts. Regeneration uses the private simultaneous and moving camera outputs from [the previous replay](POSE_CONFOUNDS.md#reproduction). Use new destination names.

```powershell
python -B airwatch/check_survey_gate.py
python -B -m unittest airwatch.test_survey_gate airwatch.test_resection
$sets = Get-ChildItem Results/LivePairs,Results/MotionRun -Directory | Sort-Object FullName | Select-Object -ExpandProperty FullName
python -B -m airwatch.survey_trials Results/gate @sets
python -B -m airwatch.survey_transitions Results/transitions.csv @sets
```
