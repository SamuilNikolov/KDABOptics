# Sparse report replay protocol

The primary comparison is **one distinct position per second**. The initial development run (926) saw no verified 25 m lateral alerts at 1 Hz in 96 simulated camera replays with two seconds of silence at onset. The earlier association timed out at 2.25 seconds. The new candidate keeps an established association for up to 4.25 s if the same camera, epoch, track and optical history survive. A report gap still clears persistence. The longer window applies only to association. No predicted point supplies a vote.

Freeze this implementation before drawing the 927 histories. Use a separate seed namespace and eight draws per trajectory. This is a development benchmark with new simulated report histories. The recordings have already been used. Keep the analytical and recorded-camera results separate.

## Inputs

* Use all 24 cached 16 s synthetic KDAB recordings from Cadence836, including the original candidate directions and track IDs. Heavy rain has four Diamond clips. Light rain and squall each have ten clips. Positions are relative to the calibrated KDAB eye in metres.
* Separately generate six straight analytical paths crossing at 15, 40 or 70 m/s, 750 or 2,000 m horizontal stand-off, starting 80 m above the eye with 2 m/s climb. Add 0.02° angular noise approximately per axis to synthetic rays at 30 Hz. These are continuously visible stress cases.
* At 10 Hz, jitter nominal report times by ±8 ms and generate 3 m coordinate noise with correlation 0.9 per 200 ms. A random phase subsamples the same histories at 1, 2 and 5 Hz. Delays, missing packets and repeat events are shared at the common measurement times. Noise and signs are paired across conditions. A repeated snapshot keeps the same position timestamp. Simulated velocity noise has 0.45 m/s standard deviation per component.
* Camera delivery has 25 ms lognormal median and 0.45 log standard deviation, plus 90 ms on 5% of frames in expectation. Run the comparator at its scheduled deadlines. Time includes delivery and buffering, excluding image analysis and computation.

| Profile | Position delivery | Loss and repetition | Timing of the position |
|---|---|---|---|
| Local | 60 ms lognormal median, 0.35 log SD | 2% loss, 2% repeated after 850 ms | Correct |
| Network | 350 ms median, 0.6 log SD, 800 ms extra on 10%, capped at 4 s | 15% loss, 12% repeated after 850 ms | Correct |
| Cached | Network plus 1 s | Network | Correct original stamp |
| Stale | Network | Network | After 7 s, position represents 500 ms earlier |
| Outage | Network | Network plus no reports from 7 to 9 s | Same as Stale |
| Outside | Network | Network | After 7 s, position represents 1.4 s earlier |
| Wide | Same inputs as Outside | Network | Same as Outside, receiver permits up to 1.5 s |

All rates and delays describe simulated scenarios. The [US ADS-B Out requirements](https://www.govinfo.gov/content/pkg/CFR-2025-title14-vol2/xhtml/CFR-2025-title14-vol2-part91.html) in §91.227(e) motivate 1 Hz while moving and the 600 ms default residual age allowance. They do not specify API delivery statistics. Local, network, caching and loss parameters are sensitivity settings, not measured receiver distributions. The deliberately misdated state represents a position drawn from an older trajectory at each scheduled time. It is distinct from a packet that retains its true measurement time.

## Methods and outcomes

Compare current-frame-at-arrival, timestamp only, bounded age with short association memory, and bounded age with continuous optical tracking. Each uses the same 12 m transverse allowance plus a 90 m/s allowance for sampling gaps, two initial anchors and two distinct, directionally consistent indications at least 180 ms apart. A track interrupted for over 250 ms, a camera change or competing match breaks continuity. These are research settings. No time correction is selected using the known discrepancy.

At seven seconds apply zero change, 10/25/50 m lateral, 25 m vertical or 150 m radial change. Signs alternate across draws. First compare reports to image directions, then score with offline identities. Count the first alert only, delivered by 16 s for reports dated from 7 s onward. Report **any** alert on the clean counterpart, including before onset, as a false indication. Credit a true detection only for a verified link across the contributing segment, no early indication and no alert on the matched freshness-only control. A silent result without two comparable packets is insufficient evidence. Keep every opportunity in the denominator, including missing links. Report paired wins and losses against 1 Hz, delivery by two seconds, median conditional delay and signed right/up vector error within 5 m for lateral cases. A radial shift should be treated as a blind-direction control. Do not credit it as detected 3D range.

Faster reporting means new position fixes, not polling a cache faster. Do not interpret repeated simulations as independent real flights, measured spoofing probabilities or forecasts for any particular API.
