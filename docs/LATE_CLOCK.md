# What if the independent timestamp arrives late?

An independent timestamp for each position message can help separate cache delay from movement. It can also create a convincing false displacement if its clock jumps. These tests deliberately use unreliable timing. They reuse **24 synthetic KDAB recordings**, each 16 seconds long. The timing replicates are not additional flights.

[Original timing study](WITNESS.md) · [Stream adapter](../airwatch/late_stream.py) · [Model](../airwatch/late_clock.py) · [Simulation](../airwatch/late_trials.py)

## Try the camera replay

Run in the [Airwatch environment](RECOGNITION.md). The demo needs no private cache or network access.

```powershell
python -m airwatch.late_stream --demo
python -m airwatch.late_stream --example airbus cancellation | python -m airwatch.late_stream --id DEMO --mode smooth_wait
python -m airwatch.late_stream --example diamond combined | python -m airwatch.late_stream --id DEMO --mode filter_wait --joined
```

The demo takes only the time field of the paired [companion packet](WITNESS.md), delays its arrival by 370 or 940 ms from the snapshot and omits every seventh tag. In the zero-displacement replay the original Airbus and Diamond camera alerts are −29.13 and −18.51 m. Both waiting methods stay quiet. With a +25 m displacement, the simple smoother gives +26.60 m on the Airbus and the filter misses it. At −25 m the filter gives −26.95 m and the smoother misses it. Both methods give +25.69 and −24.30 m on the Diamond. These are first camera-supported responses on two examples.

For a recording, add `--events tape.jsonl` or use standard input. Supply the existing frame, report and tick events on one monotonic arrival clock in seconds. Each position message needs a stable opaque `position_key` shared by the two sources. The producer must establish exact correspondence **without looking at residuals, aircraft position or future data**. The adapter cannot infer a match from an aircraft identifier. A report requires its snapshot `t` and either `position_t` or `seen_pos`. A corresponding timing-only event looks like this.

```json
{"kind":"position_tag","arrival_s":18.43,"data":{"id":"DEMO","position_key":"pkt-113","position_t":17.68}}
```

The reference records when the receiver updated this position. Check independence from the stale source before relying on it. Include ticks after any equal-time inputs and advance them through the recording even during silence. The adapter never invents time after the recording ends. Use `--joined` to see timing annotations before the motion and camera tests. Late metadata can inform subsequent estimates. It cannot revise an earlier output. The report age window is 0–950 ms at the snapshot, transport is at most 3 seconds, and tags more than 5 seconds old at arrival are dropped. A conflict disqualifies the tag while retained. Missing evidence is a reason to abstain.

## Fixed waits

The hidden state is unreported age in 20 ms bins from −120 to 900 ms. The transition allows 26 ms diffusion with a 12% chance per second of drawing a new offset. A broad initial distribution includes extra weight near zero. The observation is declared minus independent position time. Its likelihood has an 85 ms Gaussian core and a constant outlier floor. The median estimate uses only pairs received by the deadline, within 10.1 s before and 1.1 s after the snapshot, with at least one within 2.1 s. A long wait can admit a later snapshot already in hand. The central 80% width is a model diagnostic, uncalibrated for field use.

[All fixed-wait results](metrics/latency936/late9.csv) use seeds 730000–730008. The step case adds 160–640 ms hidden age. Each method sees identical controls and ±25 m changes. A success requires the first response after onset, correct direction, a retrospectively verified optical link, and silence on the paired unshifted case. It must pass the velocity bias test and have over 2 m of supporting image change. A missing result counts against the method. The clean column counts controls with a camera-supported alert, once per history. Epoch error is mean absolute error against receiver time on emitted packets. It excludes any error between receiver and physical state time.

| Method | Extra hold | Clean alerts / 216 | Right sign / 432 | Within 5 m / 432 | Emitted / 2928 | Epoch error |
|---|---:|---:|---:|---:|---:|---:|
| Declared age | 0 ms | 42 | 106 | 46 | 2843 | 234 ms |
| Require a direct match | 450 ms | 0 | 82 | 55 | 1880 | 39 ms |
| Simple smoother | 450 ms | 1 | 147 | 105 | 2552 | 48 ms |
| Filter | 0 ms | 1 | 134 | 88 | 2541 | 59 ms |
| Filter | 450 ms | 0 | 166 | 117 | 2630 | 46 ms |
| Filter | 1150 ms | 0 | 172 | 129 | 2537 | 39 ms |

For the two displacement directions, median delays among correct signed responses were 4.09–4.14 s with the 450 ms filter and 4.78 s with the longer hold. A low timestamp error on retained packets can hide poor coverage. The 450 ms filter was within 5 m on just **1/144** shifts of ±10 m. Its central-width screen (`cautious`, 360 ms limit) reduced the ±25 m result to 87/432. None of these methods establishes the cause of a discrepancy.

## Releasing early

The `eager` filter releases a position as soon as its own valid tag is present. Otherwise it waits up to 450 ms, then estimates the epoch from recent tags or abstains. `eager_long` allows 1150 ms. `hybrid` uses the direct match without filtering when available and estimates missing tags at 450 ms. An early release can reorder messages. The downstream receiver retains its ordinary reordering, age and camera checks. The extra hold measures time spent in the join only, separate from transport or the time needed to accumulate movement evidence.

[Early-release comparison](metrics/latency936/eager18.csv) uses seeds 740000–740017. For the step, shortening the actual average wait from 450 to 194 ms kept the same number of camera estimates within tolerance. With rare matches, waiting longer had a larger cost. The longer cap averaged **622 ms** in the sparse case. The direct-match hybrid helped on clean tags but lost ground on noisy or incorrectly assigned times.

| Release rule | Step mean hold | Median response delay for −25 / +25 m | Step within 5 m / 864 | Noisy within 5 m / 864 | Mispaired within 5 m / 864 | Step clean alerts / 432 |
|---|---:|---:|---:|---:|---:|---:|
| Smoother | 450 ms | 4.43 / 4.71 s | 207 | 133 | 129 | 1 |
| Filter | 450 ms | 4.35 / 4.54 s | 211 | 155 | 149 | 1 |
| Early filter | 194 ms | 4.01 / 4.16 s | 211 | 154 | 148 | 2 |
| Early filter, longer cap | 347 ms | 4.31 / 4.29 s | 230 | 180 | 181 | 0 |
| Hybrid | 194 ms | 4.17 / 4.23 s | 232 | 147 | 141 | 0 |

The longer cap still gave 75/432 clean alerts when both clocks shared the wrong age and 76/432 when only the reference jumped. Medians are conditional on credited signed detections. Timing policies can change which histories contribute.

## Paired check on fresh timing draws

[Paired results](metrics/latency936/late_pairs27.csv) use seeds 750000–750026. Every row compares ±25 m on the same 648 clip histories, with the same unshifted controls. Differences use the simple 450 ms smoother as the comparator. The Monte Carlo standard error keeps both signs together, pairs methods within histories and averages over 72 fixed clip and onset strata with nine draws each. It measures simulation variability on these views. It cannot quantify transfer to a new flight, camera or receiver.

| Condition | Smoother within 5 m | Filter at 450 ms | Early filter | Early gain in percentage points ± SE | Clean alerts, smoother → early |
|---|---:|---:|---:|---:|---:|
| Hidden step | 322/1296 | 354/1296 | 362/1296 | +3.09 ± 1.03 | 0 → 1 |
| Noisy tags | 200/1296 | 287/1296 | 290/1296 | +6.94 ± 1.11 | 2 → 5 |
| Reference jumps alone | 106/1296 | 127/1296 | 129/1296 | +1.77 ± 0.65 | 134 → 128 |

Under a hidden step the early filter gave 179/648 for positive shifts and 183/648 for negative shifts. Removing the camera requirement gave 573/1296 within 5 m compared with 362/1296 with it. These rules can select different first responses, so subtracting the two counts does not identify how many links were lost. Filter gains over simple smoothing survive new timing draws. The small difference between early and fixed filtering here does not establish superiority. A jump in the reference still produced a false camera indication in nearly one control in five. **Do not treat a reference clock as trusted merely because camera and feed agree after correction.**

## Timing stress tests

Every second offers one position opportunity. A uniform 30–160 ms base age is rounded to tenths in the declared field. A clock transition occurs 5–8.5 seconds into the recording. The spatial change starts 2 seconds before, at or 2 seconds after it. Physical state time has signed Gaussian 85 ms jitter with adjacent correlation 0.15 and a per-clip offset up to ±55 ms. This models errors on a common time axis, including apparent leads. Position errors are correlated with 3 m marginal deviation per axis. Velocity noise is 0.45 m/s per axis. Both position and velocity sample the same underlying epoch.

Report transport has a lognormal 350 ms median component plus an 800 ms spike with probability 10%. Reports have 15% loss and 12% chance of repeat after 850 ms. Tags arrive independently with a lognormal 400 ms median component plus 850 ms spikes at 10%, 15% loss and 50 ms Gaussian timestamp error capped at the snapshot. Camera arrival times include delay. The same frames, noise, transport, losses and tags are used for both signs and zero shift. Each history also receives one other magnitude, 10, 40 or 65 m. Do not sum the clean counts across signs or magnitudes. The CSV repeats timing totals across all magnitudes and scoring methods. `matched` counts available valid matches by release, `emitted` counts released positions, and `packets` includes positions missed at the recording cutoff. Downstream stale and ordering checks still apply.

The stress cases replace the step with no change, recovery, or a 2–6 s ramp, increase tag noise to 150 ms, raise tag loss to 57.5%, drop three seconds around onset or perturb 16% of keys' times by −400 ms or ±1 s. Two negative controls deliberately violate independence. In `shared` the reference copies the wrong age. In `reference_jump` only the reference clock jumps. The 450 ms filter generated **37 and 38 clean alerts out of 216** respectively. Under a stable clock without a step the declared baseline retained 152/432 within 5 m against 137 for the filter. Preserving an already good timestamp matters.

## Reproduction

These commands use the local Cadence836 optical recordings with hash checks and fresh output filenames. They generate the three aggregate tables in order. The stream demo above is self-contained.

```powershell
$r = 'Results/Recognition/weather'
python -m airwatch.late_trials "$r/Cadence836" "$r/late9.csv" --first 730000 --count 9
python -m airwatch.late_trials "$r/Cadence836" "$r/eager18.csv" --first 740000 --count 18 --modes smooth_wait filter_wait eager eager_long hybrid --profiles step recovery noisy sparse mispaired shared reference_jump
python -m airwatch.late_pairs "$r/Cadence836" "$r/late_pairs27.csv" --first 750000 --count 27
python -m unittest airwatch.test_late_clock airwatch.test_late_tables
```
