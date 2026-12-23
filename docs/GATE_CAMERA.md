# Moving the release policy to image tracks

Camera905 is a development replay. Select a single gate by the [analytical ranking](RELEASE_GATE.md) before starting it. Do not use the later [confirmation](RELEASE_CONFIRMATION.md) outcomes to change that choice. Show any failed screens. The 24 synthetic recordings and most report draws have appeared in earlier studies. New report noise does not make an existing recording an independent validation video.

## What changes

Run the same time-ordered receiver components used by the optional gate flag on two association policies. Ordinary drops a competing link. Historical continues the last lock in a separate provisional channel as in [Historical900](HISTORICAL_PAIR.md). The historical channel cannot modify identity, alter the ordinary trajectory or cancel an abstention. Report how often the segment had competition or its latest observation was supported by history. Split out responses with three anchors and a unique match in the preceding two seconds. A link without any unique anchor cannot earn verified credit.

Use the existing 24 camera tracks, 12 report draws per clip and 11 interventions. Keep 5 Hz reports with the perturbation starting at seven seconds. Include nominal, fast, moderate 6 m, slow 6 m and a scale doubling at onset from Block891. Add a replacement at onset from the same nominal prehistory to an independent 6 m process with lag-one correlation 0.9. The sensor history is paired across the matched zero-shift control, delay, radial change, steps and drift in each setting. The replacement also occurs on the zero-shift control.

For each association policy preserve three first responses per arm.

* Angle60 supplies the original jump or rolling estimate.
* Robust 4.5 with Linked uses the [refitted](ONSET_REFIT.md) estimate at that policy's first indication. Keep the raw indication if the refit is unavailable and count no quantified success.
* The selected gate uses a linked step only after it passes the selected requirements. Retain the separately identified sustained estimate. Keep the release time even when a later observation would be more accurate.

Record all policy outputs from measured bearings and report positions before inspecting the simulated labels. Then evaluate the uninterrupted segment against every visible synthetic identity since its start. Score the observable transverse vector at first response, with the spatial part of a simultaneous time offset separated from the timing effect. Preserve both signed components, their errors and the optical target. A response does not establish true range, altitude or the cause of a mismatch.

## Reporting rules

A successful quantification requires available evidence, a quiet matched control and prehistory, a verified track, a positive dot product with the target and a first response within two seconds with vector error at most five meters. Use all 288 opportunities per profile and case. Show the unavailable, contaminated, silent, unverified, unfitted, direction, time and precision failure counts separately. Report raw indications on the unchanged, delay and radial-only arms. Keep conditional error and latency summaries separate from unconditional success rates.

Compare like-for-like with the ordinary association under the same method and with the refitted Robust 4.5 comparison under the same association. Test the shared primary counts against Block891, Refit896 and Historical900 on overlapping conditions. Break down results by clip weather, type and motion. Heavy rain includes only the two Diamond types. These repeated, paired draws cannot support a population estimate across weather conditions.

## Reproduction

The study requires the stored Cadence836 observations and the locked development choice in `docs/CONFIRM_903_904.json`. It does not read any outcome from Confirm903 or Confirm904. Each receipt includes the instantaneous hidden transverse target and both signed components of the first estimate if available. The shared tables omit per-frame sensor records.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(2).ToString("o")
python -m unittest airwatch.test_gate_camera airwatch.test_gate_stream
python -m airwatch.gate_camera "$r/Cadence836" "$r/Camera905" --until $until
python -m airwatch.gate_camera_report "$r/Cadence836" "$r/Camera905" --publish "$r/Camera905Tables"
python -m airwatch.check_gate_camera
```

The terminal loss columns are mutually exclusive, ordered as listed above. The labels `right_abs` and `up_abs` describe absolute optical component errors in meters among signed, verified responses. The two paired reference columns use the ordinary association and the Linked refit respectively. The standalone check uses the committed archive in `docs/metrics/camera_905` and verifies the paired arithmetic, earlier shared outcomes, and subgroup totals.
