# Receiver timing experiment at one position per second

The primary question is whether a persistent jump remains distinguishable from ordinary variation in position age. Use existing KDAB camera recordings, 16 new delivery histories per recording (seeds 512–527), and six separate analytical crossings. Keep the 24 camera clips and six crossings separate. The development pilot used 440–442. Freeze this design before the evaluation. These are synthetic data, with reused imagery and new clocks.

## Clock model

The [Chicago latency study, pp. 5–6](https://arxiv.org/pdf/2008.06352) found signed mean offsets across 82 selected tracks within about 60 ms either way and reported 68% of individual estimates in ±105 ms. Those ground-system results motivate a sensitivity setting, with no claim that they describe KDAB. The [readsb format](https://github.com/wiedehopf/readsb/blob/dev/README-json.md) separates the position update age from the snapshot time. The [US ADS-B Out provisions, §91.227(e)](https://www.govinfo.gov/content/pkg/CFR-2025-title14-vol2/xhtml/CFR-2025-title14-vol2-part91.html) concern aircraft transmission and compensation. They cannot establish feed latency.

For each history draw a fixed phase uniformly within ±55 ms, plus signed 85 ms standard deviation Gaussian jitter correlated 0.15 between adjacent reports. Subtract this and actual cache age from snapshot time to get the represented state time. The receiver sees snapshot time minus position age rounded to tenths of a second. Each 1 Hz schedule uses the previous [network model](FRESHNESS_PLAN.md), including 15% independent loss, 12% repeated snapshots among deliveries, delay spikes, optical latency and correlated 3 m position errors. Use the same packets and camera measurements for zero and ±25/±50 m persistent displacements along the instantaneous velocity. The intervention starts on the first snapshot after a random onset between seconds 5.5 and 8.5. Preserve velocity except in declared stress tests.

| Profile | Source timing and changes |
|---|---|
| steady | Age between 30 and 160 ms at every opportunity |
| cache | Add 320–550 ms of age at onset, visible in the position age field |
| hidden | Identical to cache but conceal the added age from the receiver |
| burst | Cache plus no deliveries of snapshots in the first two seconds after onset |
| drift | Introduce the cache increase gradually over four seconds |
| coarse | Cache but age quantized to 500 ms |
| async | Age varying from 20 to 650 ms, velocity from 100–400 ms earlier |
| speed | Cache plus a 4 m/s positive velocity bias after onset |
| rough | Variable cache age as in async with simultaneous velocity and twice the position and velocity noise |

## Decisions

Use only received samples. The earlier velocity check is scored with nominal times and its 600 ms allowance. Its three-position image and boundary check is a separate comparison. For the new estimator, difference the positions, integrate velocity by trapezoids and model the covariance of the increments. Scan all boundaries with at least three earlier and two to six later positions in the last 12 valid reports. Reset on a gap above 3.25 s and decline sharp turns or speeds outside 8–90 m/s. The default assumes 90 ms timing jitter, 50 ms phase SD, 3 m position SD, 0.5 m/s velocity SD and 0.45 m/s common velocity bias SD. The unknown phase is shared across all observations. No true age or intervention time enters the decision.

* Compare standardized scores of 3.6, 4.4 and 5.1 with identical size, boundary and scatter checks. The scores are selection statistics, without a calibrated probability interpretation.
* Primary step rule uses 4.4, three or more later positions, at least 8 m of local change and a stronger fit than a velocity bias ramp. A follow-up estimate may update the size within four seconds after five later positions if the selected boundary and direction still match. Keep the first estimate otherwise.
* Image support requires the linked camera track across two preceding and all subsequent positions. Require a median signed projected residual over 2 m across the later positions. Retain geometries projecting at least 6% of speed. Position and velocity are shared across these checks.
* Separately screen both step and image-supported results for compatibility with a clock jump of up to ±600 ms plus two model standard errors. Count compatible outcomes as unresolved for the guarded methods. This conservative screen may suppress real displacement.

Score the first decision delivered by clip end. Count any response on a matched zero-displacement history as a false indication. A credited signed change requires a silent control, no earlier indication and correct direction. For camera-supported methods verify the full track with held-back labels. Include missed, ambiguous and incorrect outcomes in the denominator. Report accuracy within 5 m and delay. These results measure repeatability under assumptions. They do not establish malicious intent or field performance.
