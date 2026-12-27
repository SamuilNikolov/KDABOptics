# Can another 1 Hz report recover a missed displacement?

Next study · [Give both decision stages one false-alarm budget](IMAGE_JOINT.md)

**One more check recovered 66 backward shifts in 7,200 simulations with occasional timestamp substitutions.** It also recovered 56 forward shifts. Neither version flagged a matched unshifted control in this scenario. Persistent timing errors were harder. After a permanent source switch the extra check raised false calls from 2 to 11.

[Per-condition counts](metrics/pulse/image_confirm.csv) · [Paired comparisons](metrics/pulse/image_confirm_pairs.csv) · [Frozen weights](metrics/pulse/image_confirm.json)

## Decision and delay

The [original screen](IMAGE_TIMING.md) issues or declines the first candidate immediately. The new reader can hold that exact candidate until the next report with a usable measurement time. It keeps the original position, signed displacement, optical association and time. A deferred answer describes that earlier measurement. It never claims that the aircraft is still there.

The next tag must advance by at least 150 ms. The report must arrive within 3.5 seconds, with usable motion and camera evidence on the same visual track. An unsuccessful check ends the review. There are no repeated attempts. A missing tag cannot serve as the next measurement. Only delivered images enter either decision. New evidence includes changes in the camera residual, elapsed time and agreement with motion. Training labels never enter the reader.

## Occasional substitution

Here 5% of available position timestamps describe the later pulse instead. The camera and feed replay is identical for all methods. Each column has 7,200 histories per direction or control. Half of position times are available on average, with 50 ms jitter and 10 ms rounding.

| Policy | False controls | Supported forward / backward | Within 5 m forward / backward |
|---|---:|---:|---:|
| Immediate network | 0 | 989 / 299 | 574 / 207 |
| Require a repeated same-direction signal | 46 | 1,183 / 1,107 | 630 / 624 |
| Wait, logistic | 0 | 428 / 89 | 252 / 46 |
| Wait, direction network | 0 | 525 / 153 | 297 / 101 |
| Wait, distance network | 0 | 114 / 61 | 74 / 40 |
| Immediate or later direction network (`rescue`) | 0 | 1,045 / 365 | 590 / 249 |
| Immediate or later distance network (`reserve`) | 0 | 1,009 / 344 | 580 / 236 |

Relative to the immediate network, `rescue` gained **0.78 ± 0.11 percentage points forward and 0.92 ± 0.12 backward**. The within-5-m gains were 0.22 ± 0.06 and 0.58 ± 0.09 points. The 66 extra backward calls waited about 1.68 seconds on average. Including immediate answers, the average wait for supported backward calls was 0.304 seconds. The original signed distance is unchanged. More correct distances come from accepting more candidates.

Support requires a quiet paired control, a verified link at each required observation, and both displacement and estimate exceeding 10 m in the expected direction. Within-5-m counts require support. All histories, including misses, are in the denominator. Uncertainty is one paired standard error across ten groups of eight timing seeds. The ten synthetic A320neo and DA62 views repeat across seeds and conditions. Zero observed false calls cannot establish a zero field risk.

## Hard controls

| Timestamp condition | False controls, immediate → rescue | Backward support, immediate → rescue | Backward within 5 m, immediate → rescue |
|---|---:|---:|---:|
| No substitutions | 0 → 0 | 331 → 403 | 232 → 278 |
| Three-second substitution | 1 → 1 | 188 → 238 | 107 → 133 |
| Permanent switch | 2 → 11 | 119 → 133 | 46 → 55 |
| Every timestamp 30% closer to pulse | 12 → 25 | 298 → 384 | 95 → 98 |
| 600 ms step with 100 ms jitter | 0 → 0 | 237 → 297 | 35 → 37 |
| 900 ms step | 16 → 19 | 230 → 286 | 36 → 40 |

The simple repeat rule produced 435 false calls during the three-second substitution. A second biased measurement can confirm the same timing mistake. Preserve [source information](IMAGE_PROXY.md) and flag unreliable clocks when available. These experiments cannot establish spoofing as the cause of a mismatch.

The follow-up models use 15,373 candidates including 3,504 negatives. A 20-unit tanh network predicts correct direction and correct direction within 10 m through separate outputs. Training and calibration reuse the [immediate study](IMAGE_TIMING.md) conditions. Thresholds are fitted to each stage separately on maxima across six conditions in 8,064 control histories. The strict target is 0.1% per stage and the wider target is 0.5%. These are **not joint budgets**. The combination has two opportunities to trigger. The simple repeat rule is uncalibrated. No production defaults changed.

## Local replay

```powershell
python -m airwatch.image_confirm_stream --demo -100
python -m airwatch.image_confirm_stream --demo -100 --policy repeat
```

Both use the first candidate at 7.6 s and decide at 8.6 s. The network returns `indeterminate`. The simple rule accepts the −100 m discrepancy. Omit the demo to provide [local ordered events](IMAGE_SPARSE.md). For streaming use, consume the returned decision from `frame` or `report`, then call `finish` at end of input. The stored first candidate alone is provisional. The release columns in the tables refer to the initial event. The wait columns include immediate decisions at zero on supported histories.

### Reproduce with the local study inputs

```powershell
$r = "Results/Recognition/weather"
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.image_geometry_trials "$r/Cadence836" "$d" --panel confirm894000x80 --until $until
python -m airwatch.image_confirm "$d" "$d/image_confirm.json"
python -m airwatch.image_confirm_results "$d" "$d/image_confirm.csv" "$d/image_confirm_pairs.csv" --model "$d/image_confirm.json"
python -m airwatch.image_confirm_stream --model "$d/image_confirm.json" --check "$d"
python -m airwatch.image_confirm_stream --model "$d/image_confirm.json" --check "$d" --source burst --policy network --count 1
python -m airwatch.image_confirm_stream --model "$d/image_confirm.json" --check "$d" --source clean --policy reserve --budget wide --count 1
python -m unittest airwatch.test_image_confirm
```

On 27 December 2026 UTC, seeds 894000–894079 ran 07:47:28–07:49:14, fitting overlapped at 07:48:45–07:49:12, scoring ran 07:49:48–07:50:31 and ordered checks 07:51:55–07:52:57. Each simulated history lasts up to 16 seconds. Across 1,080 sequential histories and 14,193 reports, decisions matched, including a delayed acceptance. Distance differences stayed below 0.000001 m. Local p95 per report was 2.46–6.97 ms on a busy system, excluding image acquisition, rendering and detection.
