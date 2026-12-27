# KD-301 and KD-302 · first-response screen

## Evaluation plan

Does a camera-supported displacement still warrant review after allowing for a jump in the age of a 1 Hz position report? An unobserved time error Δt changes the along-track location by roughly speed × Δt. At 60 m/s a 0.5 s jump can resemble 30 m of displacement. Removing that delay can create the opposite sign. The camera can reveal disagreement with the feed without identifying the cause.

Use the [previous first-response experiment](FORWARD_FINAL.md) with fresh paired timing draws. Retain the same camera observations, path gate, opaque-key join, 15% independent loss mechanisms and 16 s observation cutoff. The camera is simulated and reused across timing draws. Report the first decision and the last accepted update within 3.5 s of that decision. Never retrospectively move the split. Keep the raw estimate fixed for the screening comparison.

- Fit on batches 0–71. Calibrate on 72–179. Both use 14 C172P, DA42 and B739 views with different timing draws. Exclude the final three stress profiles from fitting and calibration.
- Explore on batches 180–1079. Reserve 1080 onward for confirmation after freezing the comparison. These use ten different DA62 and A320neo views. This tests new timing draws on reused imagery. The original image clips have been studied before.
- Rotate 10, 15, 20, 25, 40 and 60 m shifts and three offsets per 18-batch block. The zero, forward and backward arms share timing, camera, position noise and faults. Repeated controls are paired comparisons.
- Compare the original response, a 0.65 s speed-scaled allowance and a learned screen. Neither timestamps of injected faults, identities, case names, shift sizes, correctness flags nor future observations can enter these scores. The allowance is a stress assumption, not a guarantee about live reports.
- Count every released unshifted response as a false control, even with a wrong link. A successful shifted response requires a silent matched control, a verified link, no pre-onset response and the correct direction. Also count estimates within 5 m. Include all misses in denominators. Keep signs separate and compare paired differences by timing batch.
- Stress profiles add clearance of 0.10–0.65 s of hidden state age, onset of 0.75–1.30 s of age and clearance coupled with a signed 1–3 m/s velocity change. State age is a first-order position perturbation using local velocity. These are simulated faults, not live network measurements.

## Running locally

Supply the existing Cadence836 optical cache and a fresh results directory. Choose an absolute, timezone-aware deadline no more than three hours ahead. The terminal accepts the following PowerShell commands from the project root with research dependencies installed.

```powershell
$until = [DateTimeOffset]::UtcNow.AddHours(2).ToString('o')
python -B -m airwatch.coherence_run Results/Recognition/weather/Cadence836 Results/Recognition/weather/screen --until $until
```

Add `--limit 1` for a smoke test. Resume with the same deadline and unchanged source. Place a file called `STOP` in the output directory or its parent to end before the next case. A writer lock, atomic checkpoints, 480 MiB batch storage threshold and 12 GiB free-space floor bound local work. Checkpoints contain aggregate event summaries used for analysis. They remain local. No live detector behavior changes.
