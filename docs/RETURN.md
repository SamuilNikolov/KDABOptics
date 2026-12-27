# Recovering sensitivity with an uncertain state clock

The [previous camera model](REBOUND.md) rejected many ordinary changes while protecting against hidden delay. We changed its training objective and tested new shift sizes, onset times and delay patterns. **The new contrast rule recovered some ordinary sensitivity, but it lost accuracy during temporary ageing.** The most important failure came from a pair of short delays. The original camera rule fired on 205 of 1,200 unshifted controls. A physical timing margin fired once. We did not change the default monitor.

[Continuous test](metrics/pulse/return_continuous.csv) · [Original fixed test](metrics/pulse/return_fixed.csv) · [Contrast weights](metrics/pulse/return.json) · [Joint thresholds](metrics/pulse/return_pair.json)

## Continuous timing test

Each cell gives strict hits among 2,400 signed shifts followed by indications among 1,200 controls. All methods see only delivered measurements. The shifted and control histories share their underlying scene and timing conditions.

| State age | Path reference | Prior camera | Margin | Contrast | Learned pair |
|---|---:|---:|---:|---:|---:|
| Ordinary | 840 / 3 | 323 / 0 | 408 / 0 | 415 / 0 | 386 / 0 |
| Temporary | 250 / 153 | 402 / 11 | 230 / 2 | 264 / 6 | 305 / 7 |
| Drift | 220 / 157 | 328 / 14 | 220 / 9 | 264 / 9 | 290 / 8 |
| Outage | 180 / 83 | 289 / 13 | 160 / 4 | 206 / 10 | 235 / 10 |
| Two-second ramp | 270 / 199 | 208 / 8 | 262 / 0 | 282 / 5 | 252 / 8 |
| Extra jitter | 144 / 121 | 315 / 39 | 195 / 8 | 239 / 20 | 269 / 21 |
| Two short delays | 264 / 61 | 295 / 205 | 245 / 1 | 284 / 22 | 269 / 141 |
| Sustained | 179 / 356 | 225 / 15 | 229 / 4 | 236 / 14 | 229 / 15 |
| Recovery | 192 / 106 | 213 / 12 | 223 / 4 | 237 / 6 | 230 / 10 |

With ordinary timing, contrast gained **3.83 percentage points** in strict hits over the prior camera score (paired SE 0.40). Adding optical features to the motion contrast gained 0.83 points (SE 0.30). Even so, contrast missed every one of 426 shifts between 10 and 20 m and measured only 10 of 446 between 20 and 30 m. The prior camera rule retained one and 13 respectively. The improvements were concentrated above 30 m.

With temporary age, contrast lost 5.75 points against the prior camera score (SE 0.78). During two short delays, contrast reduced false indications by 15.25 points (SE 1.24) while changing strict hits by −0.46 points (SE 0.87). Because the prior model allows only one temporary age excursion, a high camera score under two excursions can falsely support a persistent displacement. Timing and displacement remain inseparable in some geometries.

## Methods and uncertainty

Freeze all parameters on the [rebound development clips](REBOUND.md). Here the first 36 seeds fit models and the second 36 calibrate scores. Values from the evaluation columns never enter online features. Retain the existing optical gate and the plain model's distance while ranking the current release. Positive training candidates must have verified optical support, arrive on a shifted observation and measure the correct signed distance within 5 m.

* **Contrast** trains against unshifted control candidates alone. This includes 8,769 positive rows among 15,157 candidates. Quality instead includes other inaccurate shifted responses among its negatives, for 29,953 total rows. Motion omits extra image features. Balance multiplies quality and contrast. Consensus also requires all distance estimates to agree in sign.
* **Margin** subtracts 750 ms of travel from the absolute plain displacement and divides by plain uncertainty. Elapsed uses displacement magnitude divided by speed. The 750 ms value is an assumed bound on the change in state age.
* **Learned pair** compares the contrast and prior camera scores at each release. Within each branch subtract the training control 98th percentile and divide by the gap to the 90th percentile. The greater score selects the branch and distance. A tie selects the camera. Union substitutes margin for contrast. Stable further requires the plain distance to agree within 5 m with both alternatives.
* On the calibration split, take each clip and seed's maximum score across the same six timing conditions used for wide calibration, including all available prefixes. Require a score strictly greater than rank ceil(505 × 0.98) out of 504 sorted maxima. Joint rules calibrate their maximum once. Silence stays in the denominator. No 2% field guarantee follows.

The fixed-size replay was exploratory. Its ordinary and temporary strict hit counts changed from 319 to 397 and 317 to 255 respectively with contrast. For the fresh test, draw a continuous magnitude from 10 to 65 m and an offset from −3 to +3 s per clip and seed. The two short delays each last 1.5 s with a 1.5 s break. The ramp reaches the full additional age after two seconds. The remaining cases follow the earlier study. There is no independent position measurement clock.

Each screen gets one decision per history. A strict hit needs a verified first indication on a shifted report, correct direction, error ≤5 m and a quiet paired control. By-six counts the same hits within six seconds. MAE includes all verified post-onset indications. Size intervals include their lower endpoint and exclude the upper. Near means within one second either side of the timing transition. Paired errors retain complete twelve-seed blocks, ten in total, even for variable cell counts. They describe timing variation on the same ten held optical scenes. The 32,400 test histories each span at most 16 simulated seconds. Generating the continuous checkpoints took about 4 minutes 55 seconds of elapsed wall time under load.

## Try the local comparison

The [repeated-delay test](CYCLE.md) covers the guard and rescue screens, including cases where they can still fail.

Use the [keyed event contract](TRACK_REVIEW.md) for one short clip. These commands replay the bundled Diamond and add a spatial change only to the second local demo.

```powershell
python -m airwatch.return_stream --demo diamond
python -m airwatch.return_stream --demo diamond --along-m 60
```

The original initial response, revision and summary keep their existing meaning. Each additional `timing_screen` line is the first response of a separate experimental rule. These are correlated alternatives. Do not treat them as votes from independent sensors. With +60 m, margin and contrast first reported +59.40 m and the prior camera gave +56.50 m. All eight experimental rules were silent on the matched zero-shift example. The summary's `screen_prefixes` counts evaluated histories so missing evidence stays visible. A silent result cannot clear a feed. No score identifies the cause of a discrepancy.

For a counterexample, use `--demo airbus --along-m 60`. The original review estimated +62.09 m while camera, margin, contrast, guard and rescue were silent. With −60 m on that clip, rescue estimated −61.43 m. Both signs of 25 m on the Diamond were missed by all five of those screens even though the initial review measured +25.69 m and −24.30 m.

The incremental audit matched the batch decisions and distances across 1,620 histories for all eight screens. On this Windows machine, 10,060 eligible prefix updates took 1.20 ms median, 1.49 ms at the 95th percentile and 2.02 ms at the 99th. The whole audit took 12.53 s. Prefix timings include the three hypothesis fits and screen decisions. They exclude rendering, recognition, association, input decoding and model loading. This measures the cost of a 1 Hz comparison for one linked track.

## Reproduction

Use the [Airwatch environment](RECOGNITION.md) and the existing local Rebound archive. Leave the raw inputs, compressed candidates and optical traces local. Use a fresh destination. Omit `--freeze` for the published weights.

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.return_trials "$r/Cadence836" "$d/Return" --until $until
python -m airwatch.return_results "$d" "$d/Return/Metrics" --freeze "$d/Return/Metrics/return.json"
python -m airwatch.return_audit "$d/Rebound" --until $until
python -m unittest airwatch.test_return airwatch.test_cycle
```
