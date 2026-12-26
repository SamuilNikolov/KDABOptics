# Which position update was in the 1 Hz snapshot?

An independent receiver time only helps when we attach it to the right position update. The [earlier simulation](RECEIVER.md) supplied that match. Here a simulated receiver observes a sequence of updates and a separate API polls the latest eligible position once per second. We know which aircraft is being tracked. The new problem is choosing **which of its updates** was included.

**For the testbed, preserve the original per-update identifier and the first capture time before any queues.** The most convenient timestamp can select the wrong message even when every clock is working. Avoid using the suspected position itself to decide which update matches.

[Matching comparison](metrics/latency936/position/join36.csv) · [Gap handling](metrics/latency936/position/bridge72.csv) · [How the camera check works](OPTICAL_PATH.md)

Follow-up experiments measure [how much clock uncertainty each signed estimate can tolerate and whether later observations improve it](REVISION.md).

The [receipt timing study](PULSE_CLOCK.md) tests whether message spacing can warn that the receiver and API share the same delay.

## Matching under hidden delay

The 36-seed comparison has 360 unshifted histories and 720 ±25 m shifts per condition. We reused ten synthetic A320neo and DA62 camera recordings. All methods see the same 4,874 API snapshot opportunities surviving simulated packet loss, including reports that arrive too late. This table uses the integrated path and signed residual camera check.

| Matching method | Updates used | Wrong matches | Accurate / 720 | False / 360 |
|---|---:|---:|---:|---:|
| API position time | 4,583 | — | 56 | 89 |
| Nearest eligible time | 4,338 | 1,253 | 70 | 26 |
| Only one eligible time | 1,802 | 458 | 5 | 1 |
| Unique auxiliary velocity | 3,844 | 11 | 176 | 0 |
| Velocity and recent lag | 3,882 | 14 | 176 | 0 |
| 2-bit token | 3,365 | 104 | 107 | 1 |
| 4-bit token | 3,737 | 21 | 163 | 0 |
| 8-bit token | 3,871 | 0 | 177 | 0 |
| Full message key | 3,888 | 0 | 179 | 0 |

The full key gained 17.08 percentage points over declared time (paired standard error 2.23). Nearest time gained just 1.94 points (1.75). When the hidden delay cleared the full key reached 159/720 vs 55/720 with declared time. With stable timing and no hidden delay, dropping unmatched updates cost accuracy, 179 vs 230. Under a shared upstream delay the exact key made **zero matching mistakes** yet gave **73/360 false camera responses**. Knowing the correct message cannot repair a timestamp already corrupted upstream.

* At one synthetic source update per second the nearest match made zero errors. With two it missed 1,253 of 4,338 and with four it missed 2,585 of 4,572. API polling stayed at 1 Hz. The source rates and jitter are assumptions, not measurements of an aircraft or provider.
* The velocity test uses an auxiliary copy of exactly the same noisy velocity sample at both ends, quantized to 0.5 m/s speed, 1° direction and 0.5 m/s vertical speed. This is optimistic. Replacing just that matching field with the previous sample on 25% of updates raised wrong velocity matches from 11 to 506 and reduced accurate estimates from 176 to 38. The downstream motion input was held fixed. The recent-lag rule resolves multiple matching candidates only when one agrees within 100 ms of the median of up to three recent lags.
* The abbreviated tokens are controlled metadata experiments. Each message gets a random unique integer and we compare only the selected low bits. These synthetic tokens are neither native fields nor proof of identity. Even the eight-bit test saw a collision-related error in the recovery condition.
* Requiring a unique observed candidate cannot guarantee the true update was received. A missing message can leave the wrong candidate as the only one.

## Missing and suspect matches

The second experiment uses 72 further timing histories per recording. A fresh match can be missing when the API already has the message, when a tag was lost or when several candidates fit. We compared three actions on the same reports.

* **Direct** requires an accepted match. The matcher skips an already used capture. An accepted match can still be incorrect.
* **Carry** uses the latest directly measured lag for up to 2.2 s after its snapshot when the next match is missing. An imputation cannot update this anchor.
* **Confirm** keeps at most one report for up to 1.45 s. A new lag more than 110 ms from the recent anchor needs a second compatible observation. A missing or isolated inconsistent lag can instead be estimated between two agreeing neighbors. The held report is released at the later delivery. It is never backdated. Silence at expiry is a missing answer.

The table reports accurate estimates out of **1,440** shifts and false camera responses out of **720** controls for the full-key policies. These counts still use the same ten views.

| Condition | Direct | Carry | Confirm |
|---|---:|---:|---:|
| Stable | 354 / 0 | 499 / 0 | 407 / 0 |
| Hidden delay begins | 373 / 0 | 452 / 2 | 333 / 0 |
| Delay clears | 327 / 0 | 433 / 1 | 232 / 0 |
| Three-second side outage | 0 / 0 | 160 / 3 | 0 / 0 |
| Same stale source | 77 / 128 | 115 / 168 | 87 / 123 |

At delay onset carry recovered 219 ahead and 233 behind to within 5 m. Of 9,000 used updates, 7,819 had direct matches. Median delay among correct-direction responses was 4.47 seconds and median absolute error was 2.82 m. Higher sensitivity came with a cost on unreliable sources. On the shared stale stream, carry raised false responses from 128 to 168.

The direct and carry results quantify the cost of rejecting every incomplete pair. If an update arrives during an unknown timing transition, the most recent correction may also be wrong. Keep imputed and directly matched reports separate in capture logs. Waiting for confirmation can discard a genuine transition or leave too little time to establish a track.

In the CSV, `direct` counts assignments to observed messages. The wrong-match count concerns these direct assignments only. The timing error includes imputed epochs, and `wait_ms` measures the mean extra hold among used reports. A duplicate, expired report or ineligible history cannot produce a successful camera estimate.

## Timing and scoring

We generate source events on a separate time grid with ±10% of a period of jitter. For most tests the rate is 2 Hz. A 1 Hz snapshot polls the most recent update at its cutoff. Additional hidden age of 160–640 ms moves the cutoff without entering the reported age. The API states position age relative to the cutoff rounded to 100 ms. Two snapshots can contain the same source update. A shift begins at the first source event at or after the imposed time and persists across copies. Shift onset is two seconds before, simultaneous with or two seconds after the hidden clock transition, balanced by seed.

The source state still has correlated 85 ms jitter, a fixed phase within ±55 ms, correlated 3 m position errors and velocity noise. Independent receipt and application delays have medians of 3 and 9 ms. Both streams independently lose 15% of messages. API transport, slow arrivals, duplicates and camera delivery follow the [receiver experiment](RECEIVER.md). The shared-fault condition delays the independent copy too. The burst removes three seconds of side messages around the transition.

All associations are causal and use only eligible receipts already delivered for that target. A candidate must precede the snapshot and its time must be between 750 ms before and 75 ms after the declared position time. Accepted captures never run backward. Duplicate snapshots do not produce additional observations. Timing error in milliseconds compares accepted times with source event times, before residual aircraft state jitter. Low error conditional on use can hide heavy abstention.

We retain misses and abstentions. Accuracy requires the first response to occur after the displacement begins, have the right sign and verified optical association, fall within 5 m and have a quiet paired zero-shift control. An incorrect timing match is counted independently of a wrong optical association. Paired standard errors group both signs and all clips by timing seed. These experiments cannot establish rooftop reliability.

## Replay

```powershell
python -m airwatch.position_stream --example diamond combined | python -m airwatch.position_stream --id DEMO --mode track_confirm
```

This example illustrates the schema on a bundled synthetic tape. It does not reproduce the multi-rate study. Use `--joined` to see retimed reports before the camera check. Ordered JSON lines for one target can also come from `--events`. Use the existing frame and report format with a position-specific time or age. A separate receipt looks like this.

```json
{"kind":"position_receipt","arrival_s":9.51,"data":{"id":"DEMO","capture_s":9.5,"position_token":123,"join_velocity_enu_mps":[20,35,1]}}
```

Use a common time base. Supply corrected local capture time and the corresponding optional fields on both sides of the join. Keep the separate matching velocity field out of the motion estimator. The default `key` mode requires the same integer token on both messages. A missing token never silently triggers time-only matching. This adapter is an offline research tool. It does not transmit anything.

To reproduce the full study use the verified local Cadence836 cache and fresh folders.

```powershell
$r = 'Results/Recognition/weather'
python -m airwatch.position_trials "$r/Cadence836" "$r/Join36"
python -m airwatch.position_results "$r/Join36" "$r/join36.csv"
python -m airwatch.position_trials "$r/Cadence836" "$r/Bridge72" --bridge
python -m airwatch.position_results "$r/Bridge72" "$r/bridge72.csv" --bridge
python -m unittest airwatch.test_position_join airwatch.test_position_tables
```
