# Can an independent timestamp resolve hidden age?

[Follow-up with correction before camera gating](CLOCK_PRECHECK.md)

**A second time source helped only when it carried information about the age of the position.** In a controlled simulation, a timestamp that repeated the feed clock left all 118 broadside false responses intact. A hypothetical position timestamp with 100 ms independent noise reduced that to two. This is a requirement study. It is not evidence that a deployed service or aircraft provides such a timestamp.

[Aggregate results](metrics/pulse/clock_witness.csv) · [Matched geometry experiment](GEOMETRY_CONTROL.md) · [Simulation and rule](../airwatch/clock_witness.py)

## What was simulated

Use 180 fresh timing draws (seeds 7500000–7500179) and the same geometry, velocity and camera noise as the controlled experiment. Compare 10% transverse motion and a broadside view. The aircraft travels at 60 m/s. Retain the 1 Hz snapshot cadence, imperfect key matching and packet loss. Apply either no additional state age or a 0.5 s age increase at the shift onset. Cross each with no offset and ±30 m offsets. Test both an API-only timing change and a delay affecting both timing paths.

The simulated witness stamps the source pulse time minus the added state age. The original sub-pulse timing jitter, position noise and velocity error remain. This assumes the timestamp follows the position through caching, is available by the first decision and has independent noise. The echo variant instead stamps the same epoch as the report. It cannot reveal hidden state age. Neither the actual lag nor the correct offset is passed to the adjustment function.

For each candidate, compute the median of declared epoch minus witness timestamp on each side of the first detected boundary. Require two finite timestamp pairs per side. Add the change in this median multiplied by reported speed to the signed displacement. Release when absolute displacement exceeds 15 m, with and without correction. This comparator differs from the learned screening rules. A paired success needs a quiet control, correct direction and verified identity, and cannot precede onset. Every count includes missing candidates in its denominator.

## Broadside results for API-only delay

Each cell has 180 opportunities. Column two is a control with 0.5 s extra state age and no displacement. Column three is a true backward shift without that extra age. The last two columns combine the two faults. Timestamp noise is a per-sample Gaussian standard deviation. The 20% and 50% dropout rows use 100 ms noise plus independent missing readings. The jump rows add a sudden change in witness clock bias at onset, also with 100 ms noise.

| Time evidence | Stale control false | Backward only success | Backward + stale success | Backward + stale within 5 m |
|---|---:|---:|---:|---:|
| None | 118 | 118 | 29 | 0 |
| Feed echo, 20 ms | 118 | 118 | 29 | 0 |
| Independent, 20 ms | 0 | 118 | 146 | 97 |
| Independent, 100 ms | 2 | 117 | 140 | 65 |
| Independent, 200 ms | 19 | 107 | 120 | 44 |
| Independent, 350 ms | 48 | 95 | 85 | 28 |
| 20% dropout | 3 | 108 | 127 | 59 |
| 50% dropout | 1 | 56 | 60 | 28 |
| Clock jumps −250 ms | 53 | 62 | 69 | 9 |
| Clock jumps +250 ms | 62 | 118 | 85 | 14 |

Relative to no adjustment, the 100 ms case reduced stale-control releases by 64.44 ± 3.62 percentage points (paired standard error over 60 groups of three offsets). Adding a constant 350 ms bias to the 20 ms witness reproduced every decision count because the two medians cancel it. A changing bias does not cancel. With 50% dropout, 62 of the 118 stale-state candidates lacked enough timestamps. A low false count there partly reflects abstention.

For the less transverse view, 100 ms noise reduced the corresponding 95 false responses to one and retained 94 of 95 backward-only successes. With both timing paths delayed and no additional state age, broadside false controls fell from 77 to zero. The shared-fault results and missingness counts are in the CSV.

## Cancellation before detection

**Zero of 180 forward shifts were recovered** when a +30 m shift coincided with an extra 0.5 s of age under API-only delay, even with the best witness. The two effects cancelled at 60 m/s before the camera-supported gate could trigger. A correction applied only after candidate generation cannot recover these cases. The next comparison should use timing evidence earlier, while preserving an uncorrected path for unreliable clocks.

## Reproduction

```powershell
$until = [DateTimeOffset]::UtcNow.AddMinutes(15).ToString('o')
python -B -m airwatch.clock_witness Results/Recognition/weather/screen Results/witness.csv --count 180 --until $until
python -B -m unittest airwatch.test_clock_witness
```

The first directory only supplies a local stop marker. Use an unused output filename. The CSV reports the change in control release or paired success against no adjustment. Other columns distinguish failure to generate a candidate, insufficient time evidence, released responses and estimates within 5 m. These findings concern timing ambiguity, not a diagnosis of jamming or spoofing.
