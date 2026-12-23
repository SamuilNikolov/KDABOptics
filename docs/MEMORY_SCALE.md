# Short-memory report errors

[Dose866](DIRECTIONAL_SENSITIVITY.md) showed only 17 of 320 signed lateral detections at 25 m with Fast when successive 3 m errors had correlation 0.4. The median late error was smaller than under 0.9 correlation. The original roughness rule treated larger packet-to-packet changes as a reason to widen the uncertainty region. It could miss a sustained discrepancy when successive errors cancel rapidly in the two-second mean.

## Causal correction

Keep the same optical measurements, transverse positions, ±250 ms timing segment and two-vote rule as [Peak](RAPID_SCALE.md). A separate history compares the report's departure from a constant velocity prediction over two time scales. Each triple compares its middle position with a time-weighted interpolation of the endpoints. Normalize its Euclidean residual using the exact timestamps under 3 m errors and nominal correlation 0.9. Compare triples with neighbors one packet apart against triples five apart, paired by **last** timestamp. Take the ratio R of the long-lag median to the short-lag median over 50 pairs ending ten reports before the decision. This needs 70 uninterrupted 5 Hz packets. Use Peak during warmup and reset on the same interruptions.

For an AR(1) coefficient r and equally spaced packets, the variance factor of a lag-j triple is 1.5 − 2 rʲ + 0.5 r²ʲ. The variance factor of the mean is the average of r raised to each absolute pairwise index difference in 11 packets. These define a reference table at r from 0 to 0.9 in steps of 0.01. Its horizontal coordinate is the ratio of long to short triple standard deviations relative to that ratio at 0.9. Its vertical coordinate is the ratio of mean to short-triple standard deviation, again normalized at 0.9. This approximation ignores the effect of jitter on the mapping and the actual number of packets in the optical mean. It does not measure the physical receiver noise.

- Direct, Moderate and Cautious multiply the Peak inflation by the interpolated table value at R, R + 0.10 or R + 0.20 respectively, bounded between 0.25 and 1.
- Screened and Strict use a multiplier of 0.45 only if R ≤ 0.80 and the median short-lag scale in **each** 25-pair half reaches 2.25 or 2.50 respectively. Otherwise keep Peak.
- All radii remain at least nominal. Corrections affect the full region, including its angular contribution. The estimated transverse vector never changes.

A small pilot showed new false episodes with the direct correction under abrupt noise changes. The two screened variants were added after this observation. All results here are development evidence. A late report jump eventually enters the calibration history. Maneuvers, timing jitter, slowly varying bias and combinations of noise parameters can invalidate this model.

## Evaluation

Memory870 repeats all 900 analytical circuits from Rapid858. Identical nominal, Fast and Peak exposure and episode counts are required for every circuit. A reduced threshold may join or split episodes. Compare both active packet counts and clusters. Memory871 repeats the complete analytical grid from Dose866 with five extra treatments. Every earlier output, including signs, time, displacement errors and interval containment, must reproduce its original receipt. The three original rules are reference comparisons. This adds 3,136,000 model comparisons on the same development stations. No visual detection, independent aircraft identification or prospective trial is implied.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m airwatch.memory_controls "$r" "$r/Memory870" --until $until
python -m airwatch.memory_trial "$r" "$r/Memory871" --until $until
python -m unittest airwatch.test_memory_scale
```

The control archive counts additional active packets relative to Peak, alongside the number of packets with calibrated histories and reduced thresholds. Directional gains and losses are paired comparisons with Peak at the same station, noise draw and dose. A method can lose paired credit when its own control alerts.

```powershell
python -m airwatch.memory_report controls "$r" "$r/Memory870" --publish "$r/Memory870Tables"
python -m airwatch.memory_report direction "$r" "$r/Memory871" --publish "$r/Memory871Tables"
python -m airwatch.check_memory controls
python -m airwatch.check_memory direction
```

## Local packet comparison

```powershell
python -m airwatch.memory_stream --events "$r/AxisExample852/events.jsonl" --id S04 --hold-ms 250
```

The CLI accepts the same local mixed arrival stream as [track replay](TRACK_STREAM.md). Every released report shows the original trajectory diagnostics, eight region policies and the elapsed time since the most recent unique association on that continuous history. A missing age means no retained unique association. A unique match is relative to the available tracks and reports. It cannot confirm identity. The separate support counts cover the current optical mean and, once ready, the 60 earlier packets used for the roughness comparison. Never use the history-only count as independent evidence of identity.

On the 16-second A320neo development pass the CLI reproduced all 80 in-memory reports and matched every nominal, Fast and Peak region in the original combined replay. Of 71 measured reports, 40 were active under Fast and 36 under Peak. None of the five changes altered the active count. The maximum age of the last unique association was 7.95 seconds. The first eligible calibration history contained 20 unique and 40 historical links. With no added report noise the first ratio was 11.53, far above the table. This is one example of maneuver and step effects on the ratio. Seven in-memory passes after image inference took a median 87 ms per clip on this Windows CPU.

## Memory870 control results

[7,200 circuit comparisons](metrics/memory_870/summary.csv) cover 900 analytical runs under nine conditions. Every row below contains 20.67 simulated hours shared by all policies. These are false-response episodes, counted once per uninterrupted run of active packets. The [per-circuit table](metrics/memory_870/circuits.csv) also records clusters, active packet counts and support.

| Condition | Peak | Fast | Direct | Moderate | Cautious | Screened | Strict |
|---|---:|---:|---:|---:|---:|---:|---:|
| Matched | 2 | 2 | 6 | 5 | 3 | 2 | 2 |
| Short memory | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 6 m noise | 5 | 10 | 1,096 | 334 | 40 | 50 | 8 |
| Switching noise | 7 | 18 | 600 | 211 | 56 | 16 | 8 |
| Interrupted 6 m noise | 2 | 31 | 321 | 94 | 13 | 13 | 3 |
| Combined | 5 | 23 | 396 | 180 | 75 | 18 | 11 |

Even Strict introduced six more combined episodes than Peak. With 6 m noise it reduced the threshold on just 247 of 371,500 measurements but added seven active packets. With short memory it reduced the threshold on 201,289 measurements with zero observed false responses. A blanket relaxation would be poorly supported. These results motivate a separate sustained-direction test that keeps the original interval intact.

## Memory871 sensitivity results

[3,136,000 additional analytical comparisons](metrics/memory_871/summary.csv) reproduced every original station result for three reference rules. [Dose levels](metrics/memory_871/levels.csv) retain the same sustained 90% definition as Dose866. The table gives paired correct signs by nine seconds, each out of 320 opportunities with no additional sampling delay. The last column is median first response time among paired detections of a 25 m lateral shift under short-memory errors.

| Policy | 25 m lateral, matched | 25 m lateral, 6 m noise | 25 m lateral, short memory | 15 m up, short memory | Short-memory lateral delay |
|---|---:|---:|---:|---:|---:|
| Fast | 287 | 221 | 17 | 0 | 3.27 s |
| Peak | 286 | 204 | 7 | 0 | 4.63 s |
| Direct | 287 | 209 | 289 | 313 | 1.27 s |
| Moderate | 287 | 210 | 283 | 303 | 1.43 s |
| Cautious | 286 | 208 | 250 | 249 | 1.67 s |
| Screened | 286 | 205 | 256 | 241 | 1.87 s |
| Strict | 286 | 204 | 239 | 199 | 2.27 s |

Strict gained 232 short-memory lateral detections over Peak with none lost. At 6 m noise it matched Peak on this dose, but introduced three more false episodes in the full circuits above. Direct's apparent gain at 6 m noise conceals 33 paired gains and 28 losses. Only 279 controls stayed quiet, compared with 319 for Peak. In contrast, the nominal threshold alone detected 290 short-memory lateral changes, yet kept only 142 controls quiet under 6 m noise.

The two-lag comparison recovered much of the sensitivity when position noise averaged out rapidly. It could not safely identify every such condition. Retain the original measurement and interval for auditing. [Persistent direction](PERSISTENT_DIRECTION.md) tests the alternative of waiting for more consistent evidence.
