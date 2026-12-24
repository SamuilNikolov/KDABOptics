# When does a jump look like a common time error?

[Previous peer experiment](PEER_CLOCK.md) · [Raw counts and delays](metrics/latency936/gateway12.csv)

[Target timing uncertainty](GATEWAY_BOUNDS.md) measures what remains identifiable when the target shares some, all or none of the inferred delay.

At 1 Hz, the same half-second increase in age corresponds to a 10 m shortfall at 20 m/s and a 35 m shortfall at 70 m/s. A common 25 m shift instead looks equally large in metres. This gives independent reference tracks a way to distinguish the two explanations when their speeds differ. At equal constant speeds the two inputs can be identical. The estimator then returns an ambiguous result.

## How the test works

Use the same 20 simulated camera tapes arranged in four groups of five. The recordings were made separately. Each synthetic group aligns them to one 16 s window, giving four reference tracks for each target. We ran 12 new timing histories (650000–650011), with independent sampling phases, losses, signed jitter, camera delays and delivery spikes. We kept every scheduled case. The 240 reference panels for each condition overlap substantially because clips are reused. A quiet result can mean abstention.

Every second the algorithm uses up to 12 released positions per other aircraft. It subtracts measured progress from velocity-integrated travel, accounting for correlated position, timing and velocity noise. At each candidate boundary it fits two single-parameter models. One uses the same delay multiplied by each aircraft's speed. The other uses the same distance. Each fit uses at least three aircraft with at least three positions before and two after the boundary. The target never votes. Each model maximizes its weighted fit improvement over the candidate boundaries.

A decision requires a score of at least 25, a margin above 5 over the competing model, three directionally consistent votes exceeding 1.5 standard errors, and residual scatter at most five times the remaining degrees of freedom. A time change must be within 850 ms. These are exploratory thresholds. The linked variant also requires at least two references with camera associations around the proposed split. Persistence requires compatible decisions at two successive checks. No known onset, cause or true clock correction enters the estimator.

### Peer classifications

| Change on references | First linked time / 240 | First linked distance / 240 | Persistent time / 240 | Persistent distance / 240 |
|---|---:|---:|---:|---:|
| Shared delay increase | 133 | 6 | 116 | 0 |
| Shared recovery | 104 | 7 | 101 | 0 |
| Same 25 m backward displacement | 10 | 216 | 2 | 210 |
| Same 25 m forward displacement | 11 | 221 | 1 | 220 |
| Same 15 m backward displacement | 3 | 145 | 0 | 113 |
| Separate delay changes | 122 | 32 | 82 | 16 |
| No change | 0 | 0 | 0 | 0 |

The unlisted remainder had neither accepted classification. The linked time estimate had a conditional mean absolute error of 46 ms on shared increases. Persistence reduced this to 33 ms, cost a second of median response time (3.34 to 4.34 s) and classified fewer histories. On separate increases, 82 panels still looked like persistent common delays. The increases all occurred within a 3.5 s range. Timing agreement across references cannot establish a shared infrastructure cause.

## Does the estimate help locate the target?

On a time decision, re-evaluate the buffered target stream with the estimated age added after the proposed boundary. For recovery apply the inferred extra age before that boundary. Positions and arrival times are unchanged. No corrected answer is released before the peer decision. The interval variant drops target snapshots inside the unresolved split interval. The agreement variant requires the native and corrected branches to flag the same direction. These variants abstain without a time decision. The review variant waits until 16 s and uses agreement after a persistent time decision, otherwise the existing clock guard.

The table uses only the **camera-supported target** rule for ±25 m with a shared cache increase. Direction credit requires a silent paired zero-shift control, no early response, the correct sign and a verified optical link. False controls are counted once. Both signs and all misses enter the denominator.

| Method | False / 240 | Right sign / 480 | Within 5 m / 480 |
|---|---:|---:|---:|
| Native | 45 | 156 | 30 |
| Original clock guard | 0 | 132 | 12 |
| First linked time decision | 0 | 119 | 77 |
| Persistent time decision | 0 | 103 | 71 |
| Omit uncertain boundary | 0 | 113 | 79 |
| Require both directions to agree | 0 | 63 | 37 |
| End-of-window review | 0 | 109 | 43 |

When the clock recovered instead, the persistent method got 56 estimates within 5 m against 28 for native. The reference link test made little difference compared with the motion-only reference fit on these tapes. The timestamp estimate is useful only under its assumptions. When **only the peers** had a delay increase, applying their first linked estimate to the clean target caused **42/240** false camera-backed indications. Requiring agreement suppressed these, with only 6/480 estimates within 5 m. The same clock evidence is observed with and without target participation. Never infer a target's clock from consensus alone.

## Reproduction

Run the tests without the private cache. The paired replay needs the [Airwatch environment](RECOGNITION.md) and the existing local Cadence836 cache. Supply a new CSV filename.

```sh
python -m unittest airwatch.test_gateway_fit
python -m airwatch.gateway_trials Results/Recognition/weather/Cadence836 gateway12.csv --first 650000 --count 12
```

In the CSV, `profile` identifies the timing method. The `joint` method checks target images and `bias` uses motion alone. The fields `as_time`, `as_distance` and `false` repeat across shift sizes and directions. The clock error is conditional on a time decision and measured against the target's hidden age change, even in the peer-only case. No live receiver or real simultaneous multi-aircraft data were involved.
