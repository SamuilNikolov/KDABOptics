# Does camera motion help correct an erroneous reported speed?

A speed error can accumulate into an apparent position error while we wait for more 1 Hz updates. The [first revision study](REVISION.md) found that simply extending the fit made the estimate worse under a persistent speed error. This experiment tests whether the independently observed image trajectory helps separate the two.

[Variable displacement results](metrics/velocity/test.csv) · [Fixed sizes](metrics/velocity/fixed.csv)

## Results at 3.5 seconds after the first optical response

Counts below are for 1,080 shifted tests per row, plus 540 unshifted controls. The shift is uniformly distributed from 10 to 55 m and evaluated in both directions on identical histories. Every success must have a first response after onset, a verified camera link, correct initial and revised signs, absolute error at most 5 m and a silent paired control. Misses and abstentions count against success. The false column counts unshifted first responses. Refinement does not change the decision to respond.

| Condition | Raw | Optical | Combined | Agreement | False / 540 |
|---|---:|---:|---:|---:|---:|
| New API delay | 377 | 331 | 346 | 359 | 0 |
| Delay clears | 352 | 276 | 294 | 311 | 0 |
| Persistent ±2 m/s speed error | 69 | 196 | 262 | 202 | 1 |
| Speed error builds over two seconds | 271 | 319 | 321 | 300 | 1 |
| Three-second side receiver outage | 128 | 115 | 107 | 121 | 2 |
| Extra 150 ms RMS jitter | 163 | 153 | 139 | 155 | 4 |
| Both paths delayed | 70 | 53 | 113 | 84 | 134 |
| Position state 320 ms older | 96 | 80 | 150 | 127 | 55 |

With a persistent speed error, combining the two estimates gained **17.87 percentage points** over the raw revision (paired standard error 1.83 points). Among 388 eligible responses the median absolute error fell from 8.74 to 3.48 m. The fixed-size 25 m test also improved, from 10 to 43 accurate estimates out of 360. The 15 m test rose from zero to eight out of 360. Small shifts remain particularly difficult.

With a new delay but no imposed speed bias, combined refinement cost 2.87 points (SE 1.05). Even requiring agreement lost 18 accurate estimates. The shared-delay case still produced **134 false responses in 540 controls**. A more accurate metre estimate on a subset of histories cannot establish whether an alert was appropriate. Leave the default unchanged.

## How to read the methods

A camera-supported first response fixes the split. Every future revision consumes only observations delivered up to that horizon. The raw reference uses the [fixed-split fit](REVISION.md). The slope method adds a speed bias with a 2 m/s prior scale. The weak method uses a 1 m/s scale. Both fit an unknown position intercept and a jump.

The optical method propagates one pre-split position forward and backward using observed velocities. It measures the predicted path perpendicular to the delivered camera bearings at exposure time. Projected speed drift can then be estimated with allowances for anchor, velocity and image errors. Post-split positions are excluded from this speed estimate. The subsequent metre estimate still needs the report series.

Combined adds the optical and report scores before estimating the speed correction. Both reuse the same velocity samples, so this is a heuristic and its weights are not independent confidence measures. Agreement requires both corrections to point the same way and differ by less than 1 m/s, otherwise it uses a tighter 0.45 m/s report prior. All corrections are clipped to ±3 m/s.

The experiment reuses the ten synthetic A320neo and DA62 camera recordings with 54 independent timing seeds for each evaluation set. Size and shift timing are balanced in the fixed set. Development uses 27 other seeds and 14 different B739, DA42 and C172P recordings. The drift challenge reaches a randomly signed 1–3 m/s over two seconds starting at clip second 4–10. Results share camera footage. The paired standard error groups signs and clips by timing seed and does not estimate variation at a new real airport. The cases have known simulated causes. In particular, hidden state age and displacement can remain indistinguishable.

## Reproduction

Use the local Cadence836 cache and a new output directory. Keep the input histories local.

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Speed"
python -m airwatch.velocity_tapes "$r/Cadence836" $d
python -m airwatch.velocity_results $d --role test
python -m airwatch.velocity_results $d --role fixed
python -m unittest airwatch.test_velocity_fit
```

The follow-up in `airwatch.forward_run` evaluates six displacement sizes from 10 to 60 m across three onset offsets, 13 timing and velocity scenarios, both shift directions and an unshifted control. Each complete block contains 18 batches. It saves small, checksummed outcome arrays instead of the camera exposures and raw histories. Field names distinguish scores from post-hoc evaluation labels. Never supply link correctness, early flags, imposed timing, aircraft identity, control outcomes or simulated shift magnitude to an estimator.

Use `airwatch.forward_report.COLUMNS` to read the version-one layout. Its original manifest names both the camera speed estimate and the optical displacement `optical`. The reader calls the first one `optical_mps` and retains `optical` for metres. The report compares each method with raw estimates from the same horizon and computes paired standard errors across complete 18-batch blocks. Each block includes all six sizes and offsets. The exploratory blend weights the combined estimate more when estimated speed bias is high and the camera and report estimates agree.

```powershell
# Use a fresh folder and a UTC deadline within ten hours. Example for a short run.
$until = [DateTimeOffset]::UtcNow.AddMinutes(30).ToString("o")
python -m airwatch.forward_run "$r/Cadence836" "$r/ForwardStudy" --until $until --limit 54
python -m airwatch.forward_report "$r/ForwardStudy" "$r/Forward54.csv" --limit 54
python -m unittest airwatch.test_forward_report
```

Only report fully completed blocks. If the deadline arrives before 54 batches, select a smaller completed multiple of 18 with at least 36 batches. Create a file called `STOP` in the study folder to end a running study at the next internal check.
