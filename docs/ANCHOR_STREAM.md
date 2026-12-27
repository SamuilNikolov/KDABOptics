# Review the latest payload at 1 Hz

**Check camera pointing and report age first.** [Stress tests](OPTICAL_FAULTS.md) found false claims above 10 m on 141 of 1,200 controls with a 0.25° camera error. This diagnostic uses the original rule.

Use this local diagnostic to ask whether a particular released position supports a discrepancy larger than 10 m. It keeps the [usual keyed review](TRACK_REVIEW.md) and adds one `payload_limit` line for each released report. The [quantile model](ANCHOR.md) uses delivered camera observations, the reported velocity and up to twelve contiguous fixes. No new training or network connection is required.

## See the result

From the project root in the [Airwatch environment](RECOGNITION.md), try the bundled synthetic Diamond clip with and without an added change.

```powershell
python -m airwatch.anchor_stream --demo diamond
python -m airwatch.anchor_stream --demo diamond --along-m 60
python -m airwatch.anchor_stream --demo diamond --along-m -60
```

Among the 14 eligible payloads per replay, the zero-shift run had no claims above 10 m. Adding +60 m gave four ahead claims and adding −60 m gave three behind claims. In the positive run the successive nonzero lower limits rounded to 15.71, 2.50, 25.66, 27.47, 20.92, 2.64 and 2.46 m. The limit can weaken on a later observation. It is not an estimate of the full 60 m shift. Both 25 m examples and the Airbus ±60 m examples had **no claims above 10 m** with the default joint rule.

| Output | Interpretation |
|---|---|
| `signed_lower_m` | A lower limit on the magnitude in the indicated direction. Positive is ahead. A negative value such as −15 means at least 15 m behind under the model. |
| `ahead`, `behind` | The magnitude strictly exceeds the requested threshold. |
| `unresolved` | A usable observation did not clear the threshold. Zero cannot certify agreement. |
| `insufficient_geometry` | Missing optical support or a method-specific eligibility check failed. The limit is null. |
| `comparison_s`, `exposure_s` | Receiver-derived comparison epoch and actual selected frame timestamp as provided to the monitor. |
| `decision_s`, `emitted_s` | Logical decision time and delivery time at which the caller receives it. |
| `payload_evaluated`, `payload_claims` | Counts of eligible and above-threshold payloads in the summary. Consecutive statements may share evidence. |

The original `initial`, `revision` and summary `state` describe the original track-change detector. A new payload limit can differ, since the spatial error can have cleared or reversed. Never carry forward a previous limit after a missing report. Treat `health` and `last_fix_age_s` separately. The method concerns the source state of a payload, not a projection to wall-clock display time. It does not establish GPS interference.

For a short local recording, use the same one-target JSONL input and ticks as [track review](TRACK_REVIEW.md). The position token is mandatory. Omit the demo-only `--along-m` switch.

```powershell
python -m airwatch.anchor_stream --events events.jsonl --id DEMO --method joint --threshold 10
```

The reporting choices are 0, 10 and 25 m. The [nine methods](ANCHOR.md#what-the-camera-measures) are experimental and share a 2% calibration target on short synthetic histories. The demo and the test panels use short episodes of up to 16 simulated seconds. Longer recordings do not inherit that calibration.

## Batch parity and timing

Checked 35,826 cached linked rows in 3,240 held histories against independent incremental recomputation of the fits and limits. All nine screens at both calibration levels and all three reporting thresholds matched on eligibility, decisions and limits to within one micrometre. The largest absolute limit difference was 2.14 × 10⁻¹⁴ m or less. This audit starts **after optical association**. Separate tests check the keyed input, blank camera, link reset and truncated replay.

Under concurrent load, the incremental update took 1.05 ms median, 2.22 ms p95 and 2.80 ms p99. The audit took 36.41 s of wall time. These figures exclude rendering, image recognition and association.

```powershell
$until = [DateTimeOffset]::UtcNow.AddMinutes(5).ToString("o")
python -m airwatch.anchor_audit Results/Recognition/weather/Forward10/Anchor --until $until
python -m unittest airwatch.test_anchor_stream
```
