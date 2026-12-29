# How long does an age measurement stay useful?

**Keeping the last five report opportunities improved +25 m detection from 1,150 to 1,444 of 3,840 histories.** This result uses a 500 ms step in hidden delay and an externally known 50% share between clocks. The narrower estimates also excluded the true age on 29 tagged opportunities and raised false warnings at +15 m from 37 to 81. A stable delay after a transition does not mean the window containing that transition is stable.

[Full comparison](metrics/age_memory.csv) · [Interval filter](../airwatch/age_memory.py) · [Paired study](../airwatch/age_memory_study.py) · [Per-report control](SHARE_RANGE.md)

## When a reading goes missing

The 15 recordings come from five KDAB trajectories rendered in three skies with the second view rotating and zooming. Recorded Guarded detections and measured completion times determine which positions can be compared. The table counts histories with at least one confirmation in seven scored opportunities. The same 256 timing and noise schedules repeat across recordings. A false direction at −15 or +15 m crosses the ±20 m decision boundary. Correct and incorrect confirmations can occur in one history.

| Memory policy, 500 ms step | False at 0 m | False at −15 m | False at +15 m | Correct at −25 m | Correct at +25 m |
|---|---:|---:|---:|---:|---:|
| Current clock pair only | 0 | 2 | 37 | 959 | 1,150 |
| Three opportunities, require current tag | 0 | 3 | 75 | 1,191 | 1,393 |
| Five, require current tag | 0 | 8 | 81 | 1,221 | 1,444 |
| Five, allow one missing tag | 1 | 55 | 98 | 1,457 | 1,663 |
| Five, allow up to three missing tags | 16 | 343 | 105 | 1,802 | 1,774 |

The last rule also caused **325 false directions at zero and 200 backward calls at +25 m** when the hidden age stepped to 1.5 s. Requiring a current tag with five opportunities avoided both failures in that condition. Carrying a time correction over a gap can misdate a newly received position.

A seven-step ramp to 500 ms violated the constant-age model repeatedly. Five-slot pooling without drift lost the true age on 256 of 897 received time pairs. Allowing 75 ms of change per slot covered all 897, consistent with the designed 71.43 ms steps. On an abrupt 500 ms jump that allowance increased misses from 29 to 121. The filter retained old evidence because it could explain the new reading under its assumed drift. No memory rule was activated in the live system.

## Method

Use the [clock intervals](SHARE_RANGE.md#how-the-lower-limit-works) for the primary and auxiliary readings. If the shared fraction lies in `[L,U]`, the hidden delay lies between `(q0 − p1)/(1 − L)` and `(q1 − p0)/(1 − U)` within the original 0–1.5 s limit. With U equal to one there is no extra upper bound. Inconsistent time pairs are rejected. Lost packets cannot update memory.

For each new packet intersect recent delay intervals, expanding them by the drift allowance times their distance in slots. If the current valid interval contradicts memory, discard the history and start with that interval. A missing tag may borrow recent delay bounds only within the policy's allowed gap. Let the resulting endpoints be a and b. The age interval is `[p0 + a,p1 + b]`, intersected with `[q0 + L*a,q1 + U*b]` when a current tag exists. Expand for camera error after intersection. The previous two-in-three confirmation rule does not reset at a timing reset. No past positions are repeated.

## Repeat and audit

```powershell
python -B -m airwatch.age_memory_study Results/freshness-cases.sqlite Results/share-range.sqlite Results/age-memory.sqlite Results/age_memory.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_age_memory
```

The private v1 archive stores 140 windows, 2,100 vote arrays and source hashes. Decode the (256,13) arrays using the [screen helpers](../airwatch/screen_study.py). Bounds are float64 seconds. Status, reset flag and retained tag count are uint8. A reset affects timing history only. A missed age excludes part or all of the true age with its camera allowance. Slot counts describe the common timing schedule once, before optical availability. Do not add those counts across shifts or takes. Confirmation changes are paired against the single-report rule at the same share assumption. All 300 single-report controls reproduce the earlier votes.
