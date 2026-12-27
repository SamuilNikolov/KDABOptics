# Timing correction before the first camera response

[Follow-up with independent onset times and a three-second clock outage](CLOCK_OFFSETS.md) · [Offline provenance audit](WITNESS_AUDIT.md)

## The cancellation test

A state that is 0.5 s old at 60 m/s trails the aircraft by 30 m. A simultaneous forward offset of 30 m then puts the reported point back on the expected path. The [late correction study](CLOCK_WITNESS.md) found no initial response in 180 such side views. A timing check that waits for an initial position alarm cannot recover those cases. This follow-up asks whether the same hypothetical timestamp can help if it is used earlier.

All tests use synthetic streams. A witness stamp is the time of the source pulse, adjusted for the additional state age and corrupted with the specified errors. It is available at report delivery. The test assumes that an independent timestamp can follow the state through the cache. Local receipt time is not such a measurement. The echo case deliberately repeats the report epoch with noise.

## Comparison rules

The [precheck implementation](../airwatch/clock_precheck.py) sees the declared epoch, witness stamp at delivery, measured position and reported velocity. It moves the point by velocity times estimated age before the standard camera check. It does not change either clock, velocity, arrival time, camera ray or original input object. All methods release only above 15 m absolute estimated displacement.

- **Late** is the previous correction of the first displacement estimate from pre-change and post-change median age. If no candidate is generated, there is nothing to correct.
- **Raw** uses the present report epoch minus its witness stamp. Missing stamps leave the point unchanged.
- **Median** uses the last three available differences from a window of at most three seconds. It does not fill a missing current reading.
- **Center** subtracts an initial clock baseline estimated from the first three valid offsets. The estimate is updated as those three arrive and then held fixed. Earlier points are never revised.

The early methods ignore repeated or out-of-order epochs for estimating age and leave those points unchanged. Their temporal state is separate for every replay. All methods use the same 180 draws per arm, motion, delivered camera frames, timing conditions and paired success criteria as the [late study](CLOCK_WITNESS.md). An early correction can change which candidate is triggered or whether a candidate exists. Comparing only the histories retained by both rules would hide these changes.

## Reproduction

```powershell
$until = [DateTimeOffset]::UtcNow.AddMinutes(45).ToString('o')
python -B -m airwatch.clock_precheck Results/Recognition/weather/screen Results/precheck.csv --count 180 --until $until --reference docs/metrics/pulse/clock_witness.csv
python -B -m unittest airwatch.test_clock_precheck airwatch.test_clock_witness
```

The first directory supplies only a stop marker. Use a fresh destination. The reference check requires exact agreement with all 168 repeated aggregate rows for the selected clocks. For controls the paired difference is in releases. For shifted arms it is in verified, correctly signed successes with silent paired controls. Additions and losses use exactly the same underlying histories. Standard errors use 60 groups of three timing offsets.

## Results

**Correcting before the camera gate recovered 126 of 180 cancelled forward shifts with 20 ms timing noise, and 85 with 100 ms noise.** Late correction recovered none in either case. A copied feed epoch recovered none even with early correction. This result depends on receiving independent timing information about the position itself.

[Aggregate CSV](metrics/pulse/clock_precheck.csv). Each cell below is out of 180 histories in the broadside view under an API-only delay change. The two shift columns without added age test whether correction damaged a previously detectable shift. The stale control has no true displacement. The cancelled forward shift combines +30 m with 0.5 s of added age. All counts include missed candidates.

| Time evidence and correction | Forward only | Backward only | Stale false controls | Cancelled forward recovered | Recovered within 5 m |
|---|---:|---:|---:|---:|---:|
| 20 ms late | 127 | 118 | 0 | 0 | 0 |
| 20 ms raw | 126 | 125 | 0 | 126 | 89 |
| 100 ms late | 127 | 117 | 2 | 0 | 0 |
| 100 ms raw | 82 | 92 | 1 | 85 | 50 |
| 100 ms median | 107 | 103 | 3 | 81 | 58 |
| 100 ms center | 88 | 94 | 1 | 88 | 52 |
| 200 ms raw | 17 | 13 | 3 | 17 | 10 |
| 200 ms median | 63 | 53 | 5 | 47 | 26 |
| 100 ms, 20% dropout, raw | 91 | 98 | 4 | 53 | 32 |
| 100 ms, +250 ms clock jump, raw | 23 | 100 | 13 | 23 | 13 |
| Feed echo, 20 ms raw | 123 | 117 | 117 | 0 | 0 |

For 100 ms noise, raw early correction increased cancelled-shift success by 47.22 ± 3.20 percentage points relative to late correction. In the less transverse view, it recovered 72/180, an increase of 40.00 ± 2.94 points. Early correction also lost sensitivity. In the broadside view without extra state age it reduced total correctly signed shifts from 244/360 to 174/360. The median recovered 210/360 at the cost of lagging changes in the witness.

With shared delay, 100 ms noise and no added state age, the broadside raw method improved forward success from 27 to 80, with one false control versus zero. At 200 ms noise and 0.5 s added age, broadside forward success instead fell from 43 to 18. Higher clock noise can make a rule look quieter simply because it rarely obtains a camera-supported candidate.

A constant 350 ms bias at 20 ms noise in the less transverse view left 81/180 cancelled shifts recoverable with raw correction. Subtracting the initial median gave 106/180. This is not a cure for a clock that jumps mid-flight. The method must be tested with independently timed changes, and the witness requires field provenance before use. No runtime defaults changed. All 168 repeated late-correction rows exactly matched the earlier published counts.
