# Learning how far to adjust the first optical discrepancy

The [matched follow-up](DISTANCE_FIXED.md) isolates corrections to the distance on an unchanged set of blend decisions.

Can a model improve the distance estimate when the age of a position changes before transmission? Receipt timing cannot expose that change directly. We trained small networks to score possible corrections to a camera-supported change and compared them against [frozen physical and logistic screens](SPLIT_SCAN.md).

[Aggregate results](metrics/pulse/distance.csv) · [Portable model](metrics/pulse/distance.json)

## Held outcomes

**The network improved its own distance estimates but selected fewer useful responses than the existing blend.** Holding its decisions fixed, adjusting the distance reduced mean absolute error from 18.31 to 12.07 m across 4,910 verified post-onset responses. The paired improvement was 6.25 m (SE 0.23). Strict hits increased from 1,228 to 1,657, a gain of 2.13 percentage points on all opportunities (SE 0.23). The fixed blend reached 2,308, beating the network by 3.23 points (SE 0.23).

| Method | Responses on 10,080 controls | Signed and paired / 20,160 | Also within 5 m | Wrong sign |
|---|---:|---:|---:|---:|
| Existing path detector | 2,404 | 4,598 | 1,964 | 502 |
| Physical scan | 1,217 | 5,791 | 2,000 | 374 |
| Frozen blend | 642 | 5,568 | 2,308 | 138 |
| Motion network | 602 | 4,572 | 1,885 | 160 |
| Optical, same responses without adjustment | 589 | 4,166 | 1,228 | 167 |
| Optical network | 589 | 4,166 | 1,657 | 167 |
| Optical with direction score | 750 | 5,427 | 2,049 | 147 |
| Linear outputs | 493 | 5,345 | 1,999 | 110 |

Adding optical features to the scoring network lost 1.13 points in strict hits (SE 0.26) compared with motion features after the same required camera check. The optical network made 3,776 adjustments across 5,002 shifted-arm responses. On 50–75 m shifts, moving its own estimate gained 6.03 points in strict hits. On 8–20 m shifts the change was −0.18 points. No comparison here justifies replacing the blend. The next question is whether the adjustment helps on the blend's own decisions.

The extreme age condition alone generated 269 of the optical model's 589 control responses. Its overall control response rate was 5.84%, appreciably higher than the 2% development target. This is a synthetic shift in the state-age distribution, and these responses cannot identify the cause of a discrepancy.

Generating 30,240 replay arms of up to 16 simulated seconds each took about 4 min 25 s of wall time during concurrent work.

## Decision and training

For each linked, optically coherent candidate, consider adjusting its magnitude from −36 to +36 m in 2 m increments, preserving the observed sign and a minimum magnitude of 7 m. Each of 37 binary outputs scores whether that adjustment would yield a verified post-onset response with correct sign and absolute error ≤5 m. A separate output scores direction alone. An early or unverified candidate gets no credit. These are overlapping events. Scores do not sum to one and should not be read as calibrated probabilities.

Use 119,763 eligible candidate rows on 14 training clips from the original Scan fitting partition. Each of two networks has a single 32-unit tanh layer. Standardize features on fit data, clip at four standard deviations and train with binary cross-entropy, Adam, batch size 512 and 20 epochs. A linear model uses the same outputs. Training, fitting the cutoffs and saving coefficients took 9.61 s with one math thread.

| Method | Inputs and decision |
|---|---|
| optical | Fit statistics, motion, uncertainty and image residuals. Maximize the adjustment score |
| unchanged | Same first decision as optical. Keep the unadjusted distance |
| zero | Only the zero adjustment may qualify |
| motion | Omit the nine optical scoring features, retain the required camera link and coherence check |
| bounded | Restrict corrections to ±6 m |
| direction | Multiply the best optical adjustment score by the direction score |
| linear | Logistic outputs on the full input with no hidden layer |
| both / blend | Original physical and learned screens on the same candidates |

No neural input contains the identity, absolute position, heading, sign, timestamp, time of the change or pre/post counts. The simulator uses onset, link correctness and imposed distance only to create training labels and to score outcomes. All candidate methods see only observations already delivered. Calibrate the maximum score over each unshifted history at the original 2% target on 36 separate development seeds. Keep silent histories in the denominator. Use the first strict exceedance. Inference has no access to a paired control.

## Fresh tests

Use 144 held timing draws on ten other camera clips. Each block crosses four continuous size bands, [8,20), [20,35), [35,50) and [50,75) m, with onset 0.5–3 s before the clock change, simultaneous or 0.5–3 s after. Sizes and nonzero offsets vary by draw and clip. The largest sizes exceed the training upper bound of 65 m. Both signs and zero share identical disturbances. The 1 Hz API has asynchronous receipt timing, loss, duplicate reports and a nominal 2 Hz auxiliary receiver. Opaque update keys allow matching but cannot reveal older state before transmission.

Base age is 250 ms with clock bias and correlated jitter, clipped to 1–600 ms. The extra age step is 100–750 ms. Recovery removes it, drift adds a changing signed speed error of 0.75–3.25 m/s, ramp introduces age over 1–4 s, and combined adds stronger timing noise, speed drift and a 2.5 s side-receiver outage. Extreme uses a step of 800–1,300 ms. Both reported position and velocity refer to the older state. An abrupt increase can make state time run backward across a report pair. This stress case assumes no upstream protection against that.

Each strict hit needs a verified first response on a shifted report, correct sign, error within 5 m and a silent matched control. Wrong or early responses cannot be replaced. Mean absolute error uses verified post-onset responses and includes wrong signs. Only the unchanged comparison has identical selection by construction. Paired standard errors use twelve complete blocks of timing draws on reused views. These tests do not measure performance on new sites or field cameras.

## Run locally

The replay CLI uses the [keyed event format](POSITION_JOIN.md). The bundled recordings require no live feed. A null result means that no candidate passed. The direction variant returns +26.48 m for the +25 m Diamond cancellation example. The optical variant stays silent there and on the hidden-delay control. On this laptop, 450 monitor updates from three repetitions of ten examples took median 0.55 ms and p95 1.63 ms. Timing covers the camera association and monitor computation using existing bearings. It excludes frame inference, decoding, rendering and input delays.

```powershell
python -m airwatch.distance_stream --demo diamond cancellation --method direction
python -m airwatch.distance_stream --demo diamond hidden
python -m airwatch.distance_stream --events episode.jsonl --id TARGET
python -m unittest airwatch.test_distance
```

To repeat the benchmark, use the local Scan development archive, the synthetic optical cache and fresh output paths.

```powershell
$r = 'Results/Recognition/weather'
$until = [DateTimeOffset]::UtcNow.AddHours(2).ToString("o")
python -m airwatch.distance_train "$r/Scan" "$r/distance.json" --until $until
python -m airwatch.distance_trials "$r/Cadence836" "$r/Distance" --until $until
python -m airwatch.distance_results "$r/Distance" "$r/distance.csv" --model "$r/distance.json"
```
