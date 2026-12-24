# Can a local receiver separate staleness from displacement?

**Only if the local timing path is genuinely independent.** In this synthetic 1 Hz study we timestamp the position message before the application queue, compare its clock with a separate timestamp on the same message, and then check the displacement against recorded optical tracks.

When extra API delay appeared, the first camera-supported estimate landed within 5 m on **221/720** imposed ±25 m shifts, up from **43/720** using API time. The paired gain was **24.72 percentage points** with a Monte Carlo standard error of 1.95 points. False responses fell from 104/360 to 0/360. When the delay cleared, the corresponding counts were 208 vs 43 and 0 vs 39. Zero observed false responses on these short synthetic controls gives no field false-alarm guarantee.

![Comparison of six receiver policies under timing faults](metrics/latency936/receiver/receiver.png)

[36-seed study](metrics/latency936/receiver/ingress36.csv) · [18-seed pilot](metrics/latency936/receiver/local18.csv) · [Earlier timestamp experiments](WITNESS.md)

## Implications for recording at KDAB

Record camera exposure, raw receiver ingress, application arrival, API snapshot, position-specific age and velocity time separately. Preserve an opaque identifier shared by the **exact position update**, plus clock synchronization and queue health logs. A callsign, target identifier or nearest second alone is insufficient. If the API cannot identify the exact source update, this experiment's join cannot be assumed. The geometry and timing both need independent field calibration.

- **Before vs after the queue.** A 200–550 ms application stall caused 60/360 false responses using application arrival. Timestamping before the queue avoided those responses. Moving the stall upstream of that timestamp produced 58/360 false responses using ingress alone. The strict check then rejected 2,437 tags and recovered only 1/720 shifts within 5 m.
- **Dependent votes.** Consensus recovered 241/720 shifts when only the tag clock jumped backward. When both arrival and ingress shared an upstream stall it produced 59/360 false responses. Counting timestamps does not count independent clocks.
- **Shared stale cache.** Even strict agreement produced 97/360 false responses and only 36/720 accurate estimates. A time shift at constant speed and a spatial shift can have the same projected motion. Agreement with imagery cannot resolve that ambiguity. Treat these outputs as conditional discrepancies. They do not identify spoofing, jamming or intent.
- **Availability.** In the pilot, 55% independent tag loss reduced application arrival performance from 120/360 to 55/360 accurate estimates. A three-second side outage near the transition gave 51/360. With a remote path the strict policy in the second study produced no signed successes. Local timing assumptions cannot be carried over to a network feed without measurement.

## What the camera contributes

On hidden delay onset with strict timing, motion alone recovered 362/720 to within 5 m. Requiring a persistent optical association and a signed projected residual above 2 m yielded 221/720, split 117/360 ahead and 104/360 behind. Of 301 correct-direction responses, the median absolute error was 2.97 m and median response time was 4.11 s from the imposed onset. Requiring two consecutive compatible camera estimates 0.4–2.6 s apart gave 174/720 at a median 5.35 s. Requiring the shift to exceed the conservative clock allowance as well gave only 6/720. The image check is a corroboration constraint and does not furnish an independent clock.

The first qualifying response is scored, with no later retry. A paired control response disqualifies both signed arms. A pre-shift report, missing response, wrong sign or unverified image association earns no success. The repeat rule checks both associations. Identity labels enter scoring only. Missing observations stay in denominators. The three onset offsets are disjoint by seed. For strict timing, shifts starting 2 s before, at and 2 s after hidden delay onset scored 54, 76 and 91 out of 240 each. Different seeds, available history and time to respond all vary across those strata.

## Try the bundled recordings

```powershell
python -m airwatch.receiver_stream --demo
python -m airwatch.receiver_stream --demo --fault shared
python -m airwatch.receiver_stream --example airbus cancellation | python -m airwatch.receiver_stream --id DEMO --policy strict
```

The first demo recovers +27.10 m for the Airbus +25 m case and misses its −25 m case. With the same upstream stale source it reports −29.13 m on a zero-shift Airbus control. The demo synthesizes timing messages from bundled optical tapes. No receiver hardware or network is accessed.

The adapter accepts JSON lines on stdin or via `--events`. Supply `--id` for one target. Use `--joined` to inspect retimed reports before the camera check. Events arrive in nondecreasing `arrival_s` order. Clocks must already be mapped to the same seconds axis. The side event can precede the API snapshot.

```json
{"kind":"position_tag","arrival_s":9.512,"data":{"id":"DEMO","position_key":"p15","position_t":9.501,"ingress_s":9.503}}
```

Use the existing frame and report format from `--example`. Reports require the same position key and an explicit position time or position-specific age. Send ticks after all messages at a timestamp, including at recording cutoff. No extra time is inferred after EOF. Exact duplicates contribute once. A conflicting tag seen before release blocks that update. A late side message cannot revise an earlier output.

| Policy | How position time is selected |
|---|---|
| declared | API position time, no join delay |
| filter | Hidden-age posterior from available embedded times |
| embedded | Timestamp carried by the receiver message |
| arrival | Local application delivery minus 12 ms |
| agreement | Require embedded and corrected arrival within 80 ms, weight arrival 75% |
| ingress | Pre-queue receipt minus 3 ms |
| consensus | Median if all agree, otherwise mean of the only agreeing pair, else withhold |
| strict (default) | Require corrected ingress and embedded time within 80 ms, then use corrected ingress |

Adjust the three assumptions using `--delivery-ms`, `--wire-ms` and `--tolerance-ms`. Apart from declared timing, reports wait up to 450 ms and can release early. A missing side event allows inference from nearby matched history. A present but invalid required stamp or known disagreement blocks substitution. Strict therefore describes **checks on received pairs**. Inspect `timing.matched` separately for imputed releases. The trial uses the offline dispatch path and tests it against the streaming adapter. The timing layer is separate from the downstream frame and report reorder buffer.

## Design and reproduction

Ten fixed 16 s synthetic A320neo and DA62 camera recordings are reused across histories. The 36-seed study uses fresh timing draws after the pilot. It is an engineering comparison on familiar views, with no new real flights. Within each clip and seed, all methods share camera deliveries, report losses, measurement errors, the unshifted control and both signs. No method receives the imposed onset, direction, fault label or true receiver epoch. The control is a scoring device only.

Each history draws 30–160 ms base age reported to 100 ms precision. Extra hidden age is 160–640 ms. The aircraft state has an additional common phase within ±55 ms and correlated 85 ms jitter. API transport has a 350 ms lognormal median with occasional 800 ms spikes, 15% loss and 12% delayed duplicates. For surviving reports the side channel independently drops 15%. Nominal local delivery has 12 ms median delay, ingress about 3 ms and the tag has 8 ms Gaussian jitter plus a fixed ±8 ms offset. Faults include a 75 ms noise case, 12% incorrectly paired tags, 25% missing ingress stamps, single and correlated clock steps, and a remote path. These are test assumptions. Rooftop measurements are still needed.

CSV `error_ms` measures epoch error against receiver time among used reports. It excludes residual aircraft state jitter. `wait_ms` measures extra join delay only. `withheld` counts conflict decisions including deadlines beyond the clip, while `used` counts valid releases by cutoff. Paired differences and their standard errors are in percentage points against declared time, grouping both signs and all clips within a seed. They describe variation in synthetic histories conditional on this small set of views. Do not pool repeated controls or sum rows across policies.

From the repo root, use a verified local Cadence836 cache and new output paths. Raw inputs stay local. The bundled demos, tests and chart run without that cache.

```powershell
$r = 'Results/Recognition/weather'
python -m airwatch.receiver_trials "$r/Cadence836" "$r/Local18"
python -m airwatch.receiver_results "$r/Local18" "$r/local18.csv"
python -m airwatch.receiver_trials "$r/Cadence836" "$r/Ingress36" --start 772000 --count 36 --cases stable step recovery backward forward queue shared foreign noise remote prequeue ingress_jump missing_ingress double_fault --policies declared embedded arrival ingress consensus strict
python -m airwatch.receiver_results "$r/Ingress36" "$r/ingress36.csv"
python -m airwatch.receiver_plot
python -m unittest airwatch.test_receiver_clock airwatch.test_receiver_tables
```
