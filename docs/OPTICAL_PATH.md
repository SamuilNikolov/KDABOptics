# Testing camera corroboration on nearly head-on tracks

[Which update was in the snapshot?](POSITION_JOIN.md) tests this camera check when the receiver and API do not share an exact message key.

**At 1 Hz, checking a smooth velocity path against the camera recovered useful Airbus evidence lost by a hard viewing-angle cutoff.** That cutoff returned zero accurate estimates on 288 Airbus shifts of ±25 m during hidden delay onset. On the same histories the original image check returned 52 and the integrated path with a signed residual returned 64. On DA62 views the counts were 121, 146 and 154 out of 432. These are repeated synthetic histories, with no field validation.

The receiver must still be independent. When camera and feed disagree but two timing channels inherit the same stale data, the new camera rule alone gives little protection.

![Accurate answers that also respond to contradictory optical motion](metrics/latency936/receiver/paths/selectivity.png)

[Replication and aircraft breakdown](metrics/latency936/receiver/paths/replication.csv) · [Calibration](metrics/latency936/receiver/paths/calibration.csv) · [Faults](metrics/latency936/receiver/paths/stress.csv) · [Long controls](metrics/latency936/receiver/paths/endurance.csv)

## What counts as camera evidence?

For each feed shift we keep a recording with the original bearings and create two alternatives in which the bearings move with the feed. One moves abruptly and one transitions smoothly over two seconds. The timing, losses and positions in the reports stay identical. We verify that motion proposals do too. A response is **selective** here if it is accurate on the original observation and silent on **both** altered versions. This is a stricter test than the earlier [single intervention](RECEIVER.md). It can also reward losing the track. Altering rays cannot recreate changes to appearance, occlusion or tracking after a real maneuver.

The primary comparison uses [strict receiver timing](RECEIVER.md) and a 4.4 motion threshold. Each rule gets one first response. We require the correct sign, an error of at most 5 m, no early response, a verified optical link and silence on the paired unshifted control. Missing decisions stay in the denominator. The third numeric column counts a response on either altered version of a shift, including shifts missed on the original.

| Hidden delay onset, ±25 m | Accurate / 720 | Selective / 720 | Fired on altered bearings / 720 | False / 360 |
|---|---:|---:|---:|---:|
| Original residual | 198 | 117 | 116 | 1 |
| Hard cutoff | 121 | 98 | 26 | 0 |
| Noise-scaled residual | 184 | 125 | 80 | 1 |
| Integrated path only | 225 | 215 | 19 | 2 |
| Integrated path and residual | 218 | **215** | **11** | 2 |
| Logistic classifier | 235 | 203 | 48 | 2 |
| Paired ranking | 233 | 213 | 37 | 2 |

We chose the integrated path with a residual check (`path_level`) as the main comparison on development data. It increased selective answers by **13.61 percentage points** (paired Monte Carlo standard error 1.37) and overall accuracy by 2.78 points (0.76). The two independent sets of timing histories gave 113 vs 65 and 102 vs 52 selective answers per 360. Among 295 correct-direction responses, median error was 2.74 m and median delay 3.86 s. Of 218 accurate estimates, 114 were ahead and 104 behind. The scope of the improvement matters. Even the more sensitive logistic model missed the accuracy target on two thirds of the shifts.

- When delay cleared, selective answers increased from 116 to 196 of 720. Neither rule fired on the 360 unshifted controls.
- For 15 m shifts during delay onset the main comparison reached only 28/720 accurate and 25/720 selective. At 40 m it reached 307/720 accurate and 303/720 selective.
- On shared stale data, both the original and main comparison fired on 73/360 controls. An image can corroborate a positional disagreement while its cause remains uncertain.

## How the trajectory check works

The motion estimator proposes a split in at most twelve recent fixes. We anchor at the last fix before the proposed split and integrate the **reported velocities** forward and backward using trapezoids. Later positions do not enter that smooth reference path. The split, step magnitude, anchor, association and velocity still depend on the feed.

For each fix we retain a delivered camera ray at the estimated position time. We transport the path point to the exposure time and project its residual along the apparent direction of travel. We subtract the median pre-change offset. A stable link must cover at least two samples before and three after the proposed split. A nearly radial view can supply weak evidence without dividing by its tiny angular motion.

The test compares absolute errors under smooth camera motion and a camera step consistent with the reported displacement. Its scale combines robust pre-change scatter, a 0.2 mrad angular term, a 0.3 m floor and a propagation term growing with the square root of elapsed time. We require a majority of post-split samples to favor the smooth path and a median improvement above 0.60 scale units. The main rule also requires a signed residual above 0.50 scale units. These are engineering choices. They are not confidence levels.

Two small linear models use the same ten optical features. The first uses regularized logistic regression. The second learns to rank the original observation above a paired alternative on the same proposal. At inference each scores a single candidate. Neither sees identity, absolute time, simulated onset, condition or truth. [Weights and thresholds](metrics/latency936/receiver/paths/model.json) are portable JSON. We trained on 27 timing seeds with continuous 12–48 m shifts on C172P, DA42 and B739 clips. A separate 18 seeds on those aircraft set thresholds at a maximum 5% response rate across individual altered histories on calibration. This is not a constraint on the union of both interventions or the test false-response rate.

Each evaluation block uses 54 new seeds on ten A320neo and DA62 recordings. Size and onset offset are balanced within each block. Error estimates group both directions and every clip by seed, conditional on the recorded views. These views were used to diagnose the earlier cutoff. Testing fresh timing histories cannot establish transfer to new cameras.

## Failure tests and continuous controls

On another 27 seeds, the main rule produced 162 selective answers out of 540 at 25 m. Gradually shifting the camera clock 240 ms early or late reduced that to 131 or 105. Keeping every third frame yielded 142. A persistent ±2 m/s speed error reduced it to **43**. A three-second ±4 m/s pulse gave 93. Combined late timestamps, slower sampling, correlated angular noise and a speed pulse gave 61. The velocity reference needs separate validation.

We also ran 64 complete sets of five synthetic flight circuits with **no displacement**, including turns and taxi. Each timing condition covered the same 238,080 simulated seconds (66.13 aircraft-hours). The replay took 274.4 seconds of measured batch processing across all conditions. These runs use an ideal single tracked target with 15 Hz noisy rays from the simulated camera position. They measure the downstream screen in isolation. They do not test image detection, line of sight, real-time rendering or multi-aircraft association.

| Condition | False episodes with integrated path and residual | Episodes per simulated aircraft-hour |
|---|---:|---:|
| API times with periodic hidden delay | 509 | 7.697 |
| Independent local receipt | 1 | 0.015 |
| Shared hidden delay | 469 | 7.092 |
| 55% side-message loss | 6 | 0.091 |
| Double position and velocity noise | 28 | 0.423 |
| Same noise with matching estimator scales | 1 | 0.015 |
| 4 m/s speed bias during stale periods | 4 | 0.060 |

The simulated delay lasts 20 s in each 100 s cycle. Responses separated by more than ten seconds start new episodes. The denominator includes ineligible portions of the trajectory. With local receipt only 64,342 of 178,870 released updates supported a motion fit. The simulator deliberately repeats latency transitions often. These figures cannot predict a rooftop false alarm rate. Adjusting noise assumptions can suppress real detections too.

## Reproduce

The demo loads checked-in coefficients and synthetic rays. It reads JSON lines and adds `path` diagnostics and `path_checks` to the existing output. The original verdict is unchanged. No network access or model training is needed.

```powershell
python -m airwatch.receiver_stream --example diamond combined | python -m airwatch.receiver_stream --id DEMO --path-checks
python -m unittest airwatch.test_ray_path airwatch.test_ray_path_tables airwatch.test_path_endurance
python -m airwatch.ray_path_plot
```

To rebuild the comparison with the verified local Cadence836 recordings, choose fresh outputs. The endurance test only needs the bundled data and model. It supports a UTC deadline and stops at a local STOP file.

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/PathStudy"
python -m airwatch.ray_path_trials "$r/Cadence836" $d
python -m airwatch.ray_path_model $d "$d/model.json"
python -m airwatch.ray_path_eval $d "$d/model.json" "$d/calibration.csv" --calibrate
python -m airwatch.ray_path_eval $d "$d/model.json" "$d/replication.csv"
python -m airwatch.ray_path_stress "$r/Cadence836" "$d/model.json" "$d/stress.csv"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString('o')
python -m airwatch.path_endurance "$r/LongPaths" --until $until --limit 64
python -m airwatch.path_endurance_report "$r/LongPaths" "$r/endurance.csv"
```
