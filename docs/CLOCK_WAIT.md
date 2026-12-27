# Can a short delay help when the timestamp is missing?

[Follow-up on 360 fresh draws with common decision deadlines](CLOCK_YIELD.md)

**Yes, in these synthetic outage tests, with an important cost in decision time.** In a broadside view with both ordinary timing paths delayed and extra state age beginning three seconds before displacement, waiting up to 3.5 s for another timestamp and interpolating increased paired successes from 19 to 89 out of 360. Only 42 estimates were within 5 m. This still missed most displacements.

[Timing and error table](metrics/pulse/clock_wait.csv) · [Replay](../airwatch/clock_wait.py) · [Immediate baseline](CLOCK_GAPS.md)

## What was available

Repeat the same 180 draws per arm per timing condition as the gap comparison. In addition to the original 1 Hz snapshots, assume the presence of an independent state clock with 100 ms noise, unavailable during a three-second period. Only new timestamp evidence can arrive during the wait. The camera evidence is frozen at each original release. No future image, displacement, onset label or truth association can influence the estimate.

- **Hold** carries the last valid age difference for up to 3.5 s of report time. No added wait.
- **Nearest** waits up to the specified budget after original release for the next finite state clock reading. Use the nearer of the two available age measurements in report time. Ties favor the earlier one.
- **Linear** uses the same availability rule and interpolates the two measured age differences in report time. Both delayed rules fall back to Hold on timeout. If the earlier stamp is missing or too old, use the original point immediately.

Replay in the original queue order. Never release an estimate before all preceding evidence is available or its deadline has elapsed. Do not release beyond the episode's 16 s cutoff. Count expired candidates as misses before scoring the pairs, including the matched control. A response initiated before the true shift still fails the early-response check even if it is delivered later. No shift estimate is retrospectively relabeled.

## Results

Cells show **false controls / forward successes / backward successes**, each out of 180. The added half-second of age starts at the indicated offset from the position change. These are repeated scenarios on the same histories. The CSV includes nearest-neighbor and linear results for both budgets, expired candidates, paired differences and standard errors.

| Delay | Extra age onset | Hold | Linear 1.5 s | Linear 3.5 s | Nearest 3.5 s |
|---|---|---:|---:|---:|---:|
| API only | None | 1 / 93 / 86 | 2 / 91 / 89 | 1 / 91 / 90 | 2 / 86 / 86 |
| API only | −3 s | 9 / 14 / 15 | 8 / 26 / 26 | 2 / 60 / 39 | 1 / 46 / 43 |
| API only | Same | 15 / 78 / 31 | 8 / 74 / 48 | 2 / 46 / 89 | 1 / 79 / 58 |
| API only | +3 s | 12 / 45 / 36 | 10 / 53 / 41 | 3 / 60 / 50 | 5 / 59 / 52 |
| Shared | None | 7 / 72 / 73 | 8 / 70 / 73 | 4 / 73 / 79 | 3 / 62 / 73 |
| Shared | −3 s | 5 / 9 / 10 | 5 / 24 / 19 | 2 / 51 / 38 | 2 / 36 / 29 |
| Shared | Same | 9 / 60 / 18 | 5 / 59 / 31 | 2 / 40 / 62 | 1 / 51 / 39 |
| Shared | +3 s | 9 / 37 / 30 | 7 / 45 / 36 | 5 / 54 / 42 | 2 / 47 / 42 |

**Waiting is costly when the missing interval comes later.** Under shared delay with the age change three seconds after displacement, the median successful release moved from 3.93 to 6.52 s for forward shifts and 3.67 to 6.74 s for backward shifts with 3.5 s linear waiting. Sixteen shifted candidates and one control expired. The correct estimates within 5 m increased from 31 to 58 out of 360. The delay percentiles are conditional on success. The extra wait percentile is over candidates still available by the cutoff. Neither describes latency for misses.

**The answer depends on direction.** With simultaneous changes under shared delay the same method gained 44 backward successes but lost 20 forward successes. A smooth interpolation across an unknown step can introduce fictitious intermediate positions. A real timestamp may also be a copy of the feed clock. Do not deploy this as a correction without measuring provenance, latency and failure rates on real tracks.

## Reproduce

```powershell
$until = [DateTimeOffset]::UtcNow.AddMinutes(45).ToString('o')
python -B -m airwatch.clock_wait Results/Recognition/weather/screen Results/wait.csv --count 180 --until $until
python -B -m unittest airwatch.test_clock_wait airwatch.test_clock_gaps
```

Use a fresh destination. All 24 immediate Hold rows matched the previous comparison in candidate counts, releases, successes, accuracy counts and median delay.
