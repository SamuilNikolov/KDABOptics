# A clock bound that uses the difference between timestamps

The two clocks may share a delay. When **at most half** the hidden delay is shared, their difference limits how much of the delay can be missing from both readings. In a simulated 500 ms delay with 50% sharing, this bound retained 959 correct −25 m confirmations. Allowing a fixed 750 ms of auxiliary error retained zero. Both rules prevented all ten false directions at zero and detected only 127 of 3,840 forward +25 m cases.

[Comparisons](metrics/envelope.csv) · [Time bounds](../airwatch/age_envelope.py) · [Replay](../airwatch/envelope_study.py) · [Parent experiment](AGE_FAULTS.md)

## What was gained and lost

All counts below are histories with at least one qualifying confirmation. A full panel has 3,840 opportunities per shift across five KDAB trajectories. A positive shift places the reported aircraft farther along the runway. The timing limits are inputs to the experiment. They have not been established for a field receiver.

| Age omitted by primary | Actual share | Assumed bound | Mean interval (ms) | False at 0 m | False at −15 m | Correct at −25 m | Correct at +25 m |
|---|---:|---|---:|---:|---:|---:|---:|
| 500 ms | 50% | Trust auxiliary | 140 | 10 | 1,780 | 2,810 | 127 |
| 500 ms | 50% | Up to 750 ms short | 890 | 0 | 0 | 0 | 127 |
| 500 ms | 50% | At most 50% | 489 | 0 | 2 | 959 | 127 |
| 500 ms | 0% | Trust auxiliary | 140 | 0 | 40 | 1,929 | 2,140 |
| 500 ms | 0% | At most 50% | 739 | 0 | 0 | 0 | 2,140 |
| 1.5 s | 100% | Trust auxiliary | 140 | 2,854 | 2,854 | 2,854 | 0 |
| 1.5 s | 100% | At most 50% | 222 | 2,854 | 2,854 | 2,854 | 0 |
| 1.5 s | 100% | Allow full sharing | 1,607 | 0 | 71 | 2,100 | 0 |

An invalid 50% ceiling at full sharing still reversed 1,949 forward +25 m shifts. **No clock conflict exposed that error.** The full-sharing rule prevented all reversals in this case but gave no inside confirmation at zero shift. Its backward sensitivity at 1.5 s benefits from the actual delay being exactly at the assumed upper bound. With only 500 ms actual delay and full sharing, it detected zero −25 m shifts.

For a separate fixed 100 ms underestimate at 500 ms primary delay, allowing up to 100 ms short reduced false −15 m directions from 328 to 40 while preserving 1,112 forward +25 m confirmations. Allowing ±100 ms reduced forward confirmations to 343. These are different assumptions about which error signs are possible. No rule was selected for use in the tower.

## Construction

Use seconds. The actual age is base age `b` plus hidden age `h` between zero and `C = 1.5`. The primary measures `b` and the second clock measures `b + (1 − r)h` with an unknown share between zero and `R`. Expand both readings by the assumed ±50 ms jitter. For additive bounds, also lower the auxiliary minimum by the maximum overestimate and raise its maximum by the maximum underestimate. Call the resulting intervals `[p0,p1]` and `[q0,q1]`.

* The smallest possible age is `max(p0,q0)`.
* The largest is `min(p1 + C, q1 + R*C, (q1 − R*p0)/(1 − R))`. Omit the last term for full sharing. It follows by bounding the second clock from below by `(1 − R)(b + h) + R*b`.
* Reject empty intervals or `p0 > q1`. Add ±20 ms of camera uncertainty after intersection. Missing auxiliary readings never vote. Apply the same rule from the first opportunity, without knowing when an error begins.

The anchor rule ignores primary time and reproduces all original two-in-three votes. The 750 ms short bound is half the maximum hidden age, independent of the measured difference. It describes any share up to half but ignores how the possible error shrinks when the clocks are close. The upper and lower limits constrain time only. Spatial noise, acceleration and optical errors can still produce false directions.

## Reproduction

```powershell
python -B -m airwatch.envelope_study Results/freshness-cases.sqlite Results/age-faults.sqlite Results/envelope.sqlite Results/envelope.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_age_envelope
```

The local v1 archive contains 168 windows and 2,520 decision arrays. Join by profile, peak milliseconds, fault and rule. Actions add take ID. Decode low and high seconds as (256,13) float64, conflicts as uint8, and votes with the [screen helpers](../airwatch/screen_study.py). Tag diagnostics count the **shared** post-change schedule once, before checking optical availability. A missed age excludes contradictions and means the window fails to contain the simulated age with the entire camera margin. Mean width uses valid received tags. Do not sum these repeated diagnostics over shifts or recordings. Confirmation differences are paired against the anchor rule under the same fault. The synthetic age is used only in scoring.
