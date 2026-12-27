# Estimating signed displacement without a sample clock

The [directional follow-up](BLIND_DIRECTION.md) examines what happens when a displacement clears, reverses or is confounded by an unexpectedly long delay.

**On 5,968 supported shifts, the small neural model cut mean absolute error from 32.43 m to 16.19 m.** The paired reduction was 16.24 m (SE 0.78 m). It measured only 15 more shifts within 5 m, a gain of 0.07 percentage points across all 21,600 shifted histories (SE 0.33). Most of the improvement came from reducing large errors. The results give little evidence of improved precision at the 5 m tolerance.

The test uses one camera and a synthetic 1 Hz position feed with no independent position measurement timestamp. The earlier [untimed detector](UNTIMED.md) determines when to issue a result. The point comparison holds its direction, lower estimate and first qualifying release fixed. The separate interval experiment asks how much uncertainty remains if the interval must cover every eligible release.

[Aggregate comparisons](metrics/pulse/blind_band.csv) · [Frozen parameters](metrics/pulse/blind_band.json)

## Same first decisions

The held transfer panel uses three matched additional ages, each introduced suddenly, removed suddenly or applied for 2.5 seconds. Every group has one shift magnitude, both signs and a control under all nine clocks. Synthetic optical reference correction, velocity bias drift, delayed data, position noise, packet loss and a 2.5 s receiver outage remain present. Magnitudes range from 10 to 120 m. Onset is within three seconds of the timing transition.

| Estimate | Error on 5,968 supported shifts | Within 5 m out of 21,600 |
|---|---:|---:|
| Original integrated motion | 32.43 m | 1,257 |
| Centered camera ray | 30.92 m | 549 |
| Linear Huber correction | 20.20 m | 1,054 |
| Neural median correction | 16.19 m | 1,272 |

The correction is constrained to the original direction and at least the original lower estimate. Support requires every claim above 10 m to fit the current verified displacement with the correct sign and the entire paired control to stay quiet. **Only 27.63% of shifted histories qualified.** This conditional estimate cannot describe performance on missed or unsupported histories.

| Extra age | Supported / 7,200 | Neural MAE | MAE reduction | Within 5 m |
|---|---:|---:|---:|---:|
| 0.10–0.55 s | 1,723 | 10.96 m | 2.11 m | 492 |
| 0.55–1.20 s | 2,035 | 14.54 m | 15.51 m | 458 |
| 1.20–1.80 s | 2,210 | 21.78 m | 27.94 m | 322 |

The neural model measured **zero of 2,754 shifts below 25 m** within 5 m under this rule. Only 70 were supported. For 25–65 m shifts it measured 154 of 8,442 within 5 m. For larger shifts it measured 1,118 of 10,404. On the previously studied, separate timing draws it reduced error from 26.26 to 13.29 m on the same 5,953 supported histories.

## Intervals across an entire history

At each eligible release, the optical ray and the change from the two oldest usable fixes must agree in sign. The pair requires three preceding intervals on the current link. For each timing seed and clip, take the largest standardized interval miss over all eligible releases, directions, controls and nine age profiles. The interval must include the simulated signed displacement. If the optical identity is uncertain, require it to include zero too. Calibrate at rank 331 of 336 group maxima for a 2% development target.

Only 1,175 of 1,200 groups contained an eligible release. The other 25 contribute no observed misses. Across 133,865 eligible releases, none of the five methods produced an interval 20 m wide or narrower.

| Original calibration, fresh transfer | Groups with any miss / 1,200 | Mean full width | Supported by interval alone / 21,600 |
|---|---:|---:|---:|
| Camera ray with timing allowance | 5 | 259 m | 3,449 |
| Integrated motion | 15 | 295 m | 1,819 |
| Linear correction | 9 | 273 m | 1,254 |
| Neural median | 18 | 242 m | 2,307 |
| Neural quantiles and adaptive width | 80 | 350 m | 2,134 |

For the last column a directional claim requires the entire interval to lie beyond +10 or −10 m. Its nearest endpoint supplies the lower estimate. The original calibration covers the earlier nine age patterns. Extended calibration takes the larger cutoff from that panel and a separate development split covering 0.10–1.80 s. For the neural median the latter reduced missed groups to zero while mean width rose to 296 m. Only 914 histories still supported a direction. Even wide intervals can fail after distribution changes. Performance on repeated synthetic clips gives no operational coverage guarantee.

## Training and replay

Use the first 24 original development seeds on 14 training clips for fitting and the remaining 24 for calibration. Train on verified eligible observations only. Inputs are 54 observables from the original untimed comparison and 18 motion statistics computed through the current linked release. The network has a 32-unit tanh hidden layer and three outputs trained for the 10th, 50th and 90th percentiles of the normalized signed residual. Training runs for 24 epochs on CPU. Input features exclude aircraft identity, absolute time, age profile, true position and event labels. The neural median and linear intervals scale with speed and accumulated motion uncertainty. The conditional interval expands the predicted outer quantiles using their separation and a 5 m floor.

The new development split uses 24 seeds on the training clips. Testing uses 120 new timing seeds on ten reused, held synthetic clips. Paired standard errors use ten blocks of twelve whole seeds. The estimates share frames across many conditions.

Use the [earlier archive](UNTIMED.md), the local optical cache and fresh paths for new outputs.

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.untimed_range_trials "$r/Cadence836" "$d/UntimedRange" --until $until
python -m airwatch.blind_band_results "$d" "$d/blind_band.csv" --train --model "$d/blind_band.json"
python -m unittest airwatch.test_blind_band
```

The 9,072 development and 32,400 held histories cover up to 16 simulated seconds each. Completed blocks spanned 03:28:42 to 03:34:54 UTC on 27 December 2026, 6 min 12 s excluding the first block, fitting and scoring.
