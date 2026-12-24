# Can other visible aircraft expose a hidden clock change?

[Follow-up using differences in speed](GATEWAY.md) tests shared seconds against common metres and evaluates recovery from a stale cache.

A gateway that delays many positions together can leave evidence on other tracks. For each target this experiment withholds the target from a timing estimator and asks how well the remaining four tracks explain its apparent along-track jump. No separate receiver timestamp is provided.

This is a **synthetic composite**, assembled from separate recorded views. It does not show that five usable aircraft are simultaneously visible at KDAB. Each group uses one C172P, DA42, DA62, A320neo and B739 tape under the same simulated weather and phase. Two weather sets and two phases give 20 target clips. The heavy-rain set has only two aircraft and is omitted. Independent report and frame delivery histories are aligned to a common 16 s window. Each target gets zero, ±25 and ±50 m along-track changes with identical observations, timing and losses across arms.

### What each rule sees

* Native runs the existing detector as soon as its inputs are ready. Declared waits until both report arrival and 850 ms after snapshot, without changing the timestamp. This separates the effect of waiting for more frames from changing the position time.
* Rays projects the peer's position residual in the camera onto its apparent travel direction, then divides by projected speed. Samples below 4 m/s across the image are excluded. The first three usable samples on a continuous link set a baseline. A small projected speed amplifies angular error.
* Velocity integrates each peer's own reported velocity. A growing position shortfall divided by speed is evidence of added age. Each uninterrupted stretch uses the first three samples as its reference. Gaps above 3.25 s restart integration.
* Linked uses velocity estimates only from peers with a current optical association and at least two anchors. It requires camera support again on the target for the image-backed comparison. The camera constrains identity. It cannot independently verify an aircraft clock.
* Agree accepts the first reported-time and linked-time indications only when directions agree and response times differ by at most 2.05 s. It retains the smaller absolute estimate. Envelope also requires both jumps to exceed 640 ms times local speed plus two fitted standard deviations.

Only peer estimates already available at the decision can contribute. Each source gets one vote within 1.15 s before to 450 ms after the target snapshot. The peer cannot be the target. A correction requires at least two votes within 240 ms of the median. Positive changes above 120 ms are capped at 750 ms and smoothed for small innovations. Recent corrections may bridge 2.1 s of missing support. This specifically models increases in delay. A recovering cache tests a violation of that assumption.

### Evaluation

The target clock change and the injected shift start together at an undisclosed point between 5 and 8.5 seconds. Delay changes span 160–640 ms, with signed state-time jitter, a constant clock phase, 100 ms age rounding, delivery spikes and 15% loss at 1 Hz. Each peer's 1 Hz sampling phase is independent. The reference tapes are reused across targets, so outcomes are correlated. Correctly linked target detections require the first alert in the right direction, no early response and a quiet paired control. Link labels appear only in scoring. No ground-truth peer association is supplied to the estimator. See [timing assumptions](LATENCY_PLAN.md) and [independent timestamp study](WITNESS.md).

## Results on eight new timing histories

[All conditions, sizes, signs, delays and control counts](metrics/latency936/peer8.csv). The table below uses the image-backed rule on the **target**. Even the velocity-only reference clock still checks the target camera. Each row reuses the same 160 controls and 320 shifted opportunities at ±25 m.

| All aircraft share a delay increase | False / 160 | Correct sign / 320 | Within 5 m / 320 |
|---|---:|---:|---:|
| Native | 40 | 86 | 7 |
| Declared with identical hold | 40 | 88 | 7 |
| Rays | 19 | 83 | 21 |
| Velocity | 1 | 147 | 95 |
| Linked | 2 | 143 | 86 |
| Agree | 0 | 79 | 42 |
| Envelope | 0 | 31 | 15 |

The largest change was for forward displacements. A stale position cancels part of a forward jump. Native detected 7/160 in the correct direction and the velocity-based peer clock recovered 66/160. Its median response on credited forward detections was 4.40 s. For backward displacements the sign was already visible, but velocity-based correction increased estimates within 5 m from 5 to 49 of 160. Estimating time from optical projections alone was substantially less effective. Adding optical association on the peers did not improve on velocity in this subset.

### When the shared clock assumption fails

| Condition | Linked false / 160 | Linked within 5 m / 320 | Agree false / 160 | Agree within 5 m / 320 |
|---|---:|---:|---:|---:|
| No hidden change | 0 | 103 | 0 | 106 |
| Only target delayed | 38 | 6 | 38 | 7 |
| Only peers delayed | 50 | 27 | 0 | 59 |
| Each peer delayed independently | 9 | 45 | 7 | 19 |
| Four peers shifted backward 25 m, target clock stable | 65 | 11 | 0 | 44 |
| Shared delay except one shifted peer | 2 | 79 | 0 | 38 |
| All recover from initial delay | 19 | 13 | 19 | 12 |

**Do not apply this correction automatically to unrelated feeds.** A common apparent lag in the references can generate a false jump on a clean target. Requiring agreement protects against several peer-only failures, yet the two branches can both inherit a target-only timing error. Even the conservative envelope, with zero observed target camera false alerts in this sample, estimated only 3/320 within 5 m under target-only delay. The clock assumption needs independent justification. These results compare simulated timing patterns on reused views and cannot establish operational error rates.

### Reproduce

Use the [Airwatch environment](RECOGNITION.md) and an existing Cadence836 cache. The simulation checks each tape against its stored digest. Use an unused CSV path.

```powershell
python -m unittest airwatch.test_peer_clock
python -m airwatch.peer_trials Results/Recognition/weather/Cadence836 peer8.csv --first 620000 --count 8
```

The CSV uses `profile` for timing policy and `method` for the target detector. For each condition and policy the same control is reused for each signed size, so count it once. `age_mae_ms` measures absolute error in the **change** applied to the clock after the event, averaged over delivered target packets before the target monitor's age and end-of-clip checks. This is distinct from the total state-time error. `votes2` counts packets with at least two candidate peer votes before consensus trimming. These metadata repeat across signs and detectors. Combined rules have no unique correction.
