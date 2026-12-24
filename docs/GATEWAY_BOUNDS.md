# How much did the target's clock change?

[Separate clock and displacement times](GATEWAY_ASYNC.md) addresses the failure when a displacement arrives before or after the clock change.

[The peer timing test](GATEWAY.md) can find a delay on other tracks while the target's clock stays accurate. This experiment evaluates what can still be said if the target experienced any fraction of that change.

On 16 new timing histories (660000–660015), a full clock correction produced **67 false camera indications in 320 clean controls** when the peers alone had been delayed. Using the entire range of possible corrections reduced that number to zero in this sample. The range can easily exceed the displacement of interest.

[Results by shift and assumption](metrics/latency936/bounds16.csv) · [Implementation](../airwatch/gateway_bounds.py)

## Conditional estimates

Each peer panel is a composite of four other synthetic recordings. The target never contributes to the peer fit. After the first linked time decision, wait two more seconds or until the end of the 16 s window, whichever is earlier. Use only released reports. No time decision means no estimate. We compare three assumptions for the target.

* Independent assigns zero of the peer lag to the target.
* Shared assigns all of it.
* Unknown allows every fraction between zero and one.

For each supported split in the possible clock-change window, add the local speed times the proposed lag to the signed motion estimate. Combine the motion standard error and speed-scaled lag error in quadrature. Extend the centre by 2.58 such errors on each side. For unknown participation use the smallest lower and largest upper endpoint over both clock assumptions and all supported splits. This also encloses the intermediate fractions, as the centre is linear and the margin is convex. The estimated centre is the midpoint of the extreme point estimates. The endpoints are conditional model bounds, **not calibrated confidence limits**.

Issue a direction only if the entire range excludes zero. Image corroboration requires the signed change in projected camera residual to exceed 2 m in that direction at every endpoint and split, with a continuous target link. The optical correction is first-order in projected speed. It does not provide an independent clock.

## New target trials at ±25 m

Each row has 320 controls and 640 shifted opportunities. Direction credit requires a silent matched control, correct sign after the event and a verified link for image decisions. Coverage counts intervals containing the imposed displacement divided by intervals actually evaluated. All other counts include abstentions in the denominator.

| Actual target share | Assumption | Interval coverage | False image indications | Correct image direction | Within 5 m |
|---|---|---:|---:|---:|---:|
| Full | Independent | 106/346 | 58 | 69 | 18 |
| Full | Shared | 313/346 | 0 | 132 | 86 |
| Full | Unknown | 327/346 | 0 | 62 | 17 |
| Half | Independent | 222/346 | 19 | 107 | 32 |
| Half | Shared | 247/346 | 17 | 111 | 44 |
| Half | Unknown | 333/346 | 0 | 55 | 44 |
| None | Independent | 315/346 | 0 | 144 | 106 |
| None | Shared | 117/346 | 67 | 58 | 10 |
| None | Unknown | 328/346 | 0 | 81 | 33 |

A time decision was available on 186 of 320 panels for an age increase. Another 13 lacked enough target history to evaluate the interval. At full participation the unknown-share median interval width was 49.2 m backward and 41.3 m forward. Very few conditional centres can support a precise distance claim. On recovery from a shared delay, unknown participation covered 370 of 380 evaluated shifts and produced 61 correct camera directions out of 640.

## What breaks the model?

The inferred clock boundary is also used as the displacement boundary. Moving the displacement two seconds earlier or later breaks that assumption. With full clock participation and the unknown-share method, coverage fell to 257/346 earlier and 223/340 later. Correct camera directions fell from 62 to 16 and 10. Separating the two change times is a priority. These are reuse tests on fixed recordings and do not imply rooftop reliability.

```sh
python -m unittest airwatch.test_gateway_bounds
python -m airwatch.gateway_bound_trials Results/Recognition/weather/Cadence836 bounds16.csv --count 16
```

Tests use analytical examples. The benchmark uses the existing Cadence836 cache. The output separates motion and camera decisions. Do not add control counts across signs or sizes.
