# How uncertain is the first discrepancy report?

**On all 6,766 first reports in the broader delay test, a locally trained neural median reduced mean absolute displacement error from 39.42 to 21.69 m.** The paired improvement was 17.73 m (SE 0.77 m). This includes failed detections that issued a report and 475 cases with zero current displacement. Histories with no issued report have no distance estimate. The first reports are a small subset of 32,400 total histories, including controls.

The follow-up to the [all-release interval test](BLIND_BAND.md) asks a narrower question. How well can we estimate the signed difference the first time a detector crosses its 10 m threshold? The original [untimed two-fix detector](UNTIMED.md) chooses that instant for every method. No position sampling clock or true shift time is available to the model.

[Interval results](metrics/pulse/blind_first.csv) · [Calibration coefficients](metrics/pulse/blind_first.json) · [Directional checks and false alarms](BLIND_DIRECTION.md)

[Follow-up training on first triggers and smaller shifts](FIRST_CALIBRATION.md)

## Try a local replay

Run in the [Airwatch environment](RECOGNITION.md). The examples use synthetic camera bearings and 1 Hz positions. A hidden increase in age precedes the requested spatial change by one second.

```powershell
python -m airwatch.blind_stream --demo 0
python -m airwatch.blind_stream --demo -65
python -m airwatch.blind_stream --demo 65
```

The zero and +65 m examples produced no candidate. In the −65 m example the first trigger was −20.22 m. The neural median was −79.96 m with an empirical interval from −165.78 to −10.61 m. A late position can cancel a forward shift and compound a backward one. The trigger is a directional screen. The median and interval are separate estimates and may disagree with it.

For a local file use `python -m airwatch.blind_stream --events events.jsonl --id DEMO`. Supply one target episode of at most 16 s in delivery order with prejoined `position_t` comparison epochs, snapshot times, positions, velocities, calibrated ray observations and ticks following the [event format](TAG_STREAM.md). No position sample timestamp or token is needed. The reader can also derive a comparison epoch from `seen_pos` instead of `position_t`. Never substitute network arrival for an unknown position epoch.

The first candidate is returned once. The stream reports a direction only if the entire interval lies strictly beyond ±10 m. Otherwise it reports unresolved. No candidate does not establish agreement. Neither the interval nor the sign establishes spoofing, jamming or any other cause.

## Empirical interval coverage

All methods below used the same independent broader-age development panel for calibration with a 90% target. The test includes three matched delay bands across sudden onset, recovery and a brief delay. Width means full span.

| Estimate and scale | Mean width | Covered / 6,766 | Coverage |
|---|---:|---:|---:|
| Integrated motion, constant | 151.91 m | 5,552 | 82.06% |
| Neural median, constant | 71.71 m | 5,509 | 81.42% |
| Neural median, motion scale | 93.63 m | 5,889 | 87.04% |
| Neural quantiles, conditional scale | 90.74 m | 5,855 | 86.54% |
| Quantiles separated by speed and sign | 88.49 m | 5,905 | 87.27% |

**Every method missed the target on the broader delay test.** The local demonstration uses the conditional rule. Of its 6,212 intervals lying wholly beyond the reporting threshold, 844 missed the true displacement. An interval miss can be an error in magnitude even if the sign is correct.

The stratified rule covered 98.67% under 0.10–0.55 s additional age and 96.44% under 0.55–1.20 s. At 1.20–1.80 s it covered only 74.44% (SE 1.25 points). The longest delay accounted for 466 of the 475 reports where the displacement was zero. Those include unshifted controls and early reports before an imposed shift.

In a separate [clearance and reversal test](BLIND_DIRECTION.md) the neural median reduced error from 36.27 to 18.18 m on all 6,960 first reports. The conditional rule with its broader-age calibration covered 93.75% at a mean width of 91.71 m. Calibrating on changing shifts instead gave 90.20% coverage at 76.66 m mean width on this panel, but only 80.80% on the broader-age panel.

## Design and replay

The neural model predicts the signed residual from integrated motion. At the first qualifying report, use its median without forcing it to the trigger side. Expand the outer quantiles by a cutoff times the quadrature sum of their half-width and 5 m. The stratified variant estimates separate cutoffs by trigger sign and speed below or above 45 m/s. An unverified association must cover both zero and the simulated displacement to receive credit.

Use the rounded-up rank of 0.90 times the number of calibration reports plus one observation, computed as `ceil(0.90 × (n + 1))`. Calibration and test clips are separated. Repeated signs, timing draws and delay profiles share underlying images, so a rank target cannot guarantee coverage. Uncertainty estimates use ten blocks of twelve complete test seeds. This evaluation concerns the first claim only. It cannot establish ongoing validity after clearance.

With both prior archives available, use fresh output paths.

```powershell
$d = 'Results/Recognition/weather/Forward10'
python -m airwatch.blind_first "$d" "$d/blind_first.csv" --train --model "$d/blind_first.json"
python -m airwatch.blind_stream_check "$d"
python -m unittest airwatch.test_blind_first airwatch.test_blind_stream
```

Sequential replay reproduced batch decisions across 540 histories on the first held seed of each panel. The 35 first estimates and bounds matched within 0.00001 m. The Windows CPU run took 2.04 and 2.02 ms at p95 per linked-row call across 2,483 and 2,638 calls. These times exclude rendering, recognition, association, model loading and input delivery.
