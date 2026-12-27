# What to do when the other clock goes missing

[Follow-up measuring the cost of waiting for another independent timestamp](CLOCK_WAIT.md)

Dropping every position without a second timestamp eliminated false alarms in this comparison. **It also left only 11 successful detections in 2,880 shifted histories.** At 1 Hz, removing three seconds of positions often breaks the sequence needed to estimate a step. A low false count alone would give the wrong answer.

[Aggregate CSV](metrics/pulse/clock_gaps.csv) · [Replay code](../airwatch/clock_gaps.py) · [Staggered timing experiment](CLOCK_OFFSETS.md)

## What changed

Reuse the 180 synthetic timing draws from the staggered experiment, the broadside view, ±30 m displacement, 60 m/s aircraft and hypothetical independent state clock with 100 ms noise. As before, lose only the second timestamp for a three-second window around the change in extra state age. In the no-age comparison, use the same interval relative to displacement onset. Repeat with a delay affecting only the API and with a delay shared by both ordinary timing paths. In both cases the hypothetical state timestamp remains independent when available.

For a new report epoch with a second timestamp, correct the position before the camera check. When the timestamp is unavailable, compare three policies.

- **Raw** passes the original point through unchanged.
- **Hold** carries the most recent measured time difference for up to 3.5 s of report time. Missing timestamps never renew that interval. With no recent reading, pass the point through.
- **Omit** skips the new point. The existing trajectory checks and gap limits remain in force.

Repeated or retreating epochs use the same original point handling across methods and never refresh the held value. No method sees the injected offset, change time or aircraft identity. The extra age step, when present, is 0.5 s. The temporal offset in the table describes the start of that step relative to the displacement. The timing change in the API is a separate event.

## Results

Cells show **false controls / forward successes / backward successes**, each out of 180. Success still requires a verified link, the right sign, a quiet matched control, magnitude over 15 m and no premature response. The 2,880 shifted histories include paired repetitions of the same seeds across eight conditions.

| Delay | Extra age onset | Raw | Hold | Omit |
|---|---|---:|---:|---:|
| API only | None | 0 / 101 / 93 | 1 / 93 / 86 | 0 / 1 / 0 |
| API only | −3 s | 9 / 9 / 16 | 9 / 14 / 15 | 0 / 0 / 0 |
| API only | Same | 16 / 86 / 28 | 15 / 78 / 31 | 0 / 1 / 0 |
| API only | +3 s | 17 / 42 / 38 | 12 / 45 / 36 | 0 / 2 / 1 |
| Shared | None | 15 / 55 / 60 | 7 / 72 / 73 | 0 / 1 / 0 |
| Shared | −3 s | 5 / 6 / 9 | 5 / 9 / 10 | 0 / 0 / 0 |
| Shared | Same | 5 / 56 / 12 | 9 / 60 / 18 | 0 / 1 / 0 |
| Shared | +3 s | 4 / 13 / 6 | 9 / 37 / 30 | 0 / 3 / 1 |

For shared delay without additional state age, holding the last timing estimate reduced false controls from 15 to 7, increased shifted candidates from 125 to 148 and raised correct paired shifts from 115 to 145 out of 360. The count within 5 m rose from 61 to 81. With a later change in age, holding the last value increased both detections and false responses. With API-only delay and no age step, holding it cost 15 successes.

The CSV separates candidates from releases, paired successes, estimates within 5 m and median delay among successes. The median for shared delay and no age change under Hold was 5.19 s forward and 4.43 s backward. This excludes missed shifts. Changes and standard errors are paired with Raw in groups of three timing draws. All 12 overlapping Raw rows reproduced the prior candidate, release and success counts. This is an exploratory reuse of synthetic data. The pilot cannot establish which time source will be available on a roof.

## Reproduce

```powershell
$until = [DateTimeOffset]::UtcNow.AddMinutes(45).ToString('o')
python -B -m airwatch.clock_gaps Results/Recognition/weather/screen Results/gaps.csv --count 180 --until $until
python -B -m unittest airwatch.test_clock_gaps airwatch.test_clock_offsets
```

Use a fresh output file. The directory argument supplies a stop marker. No live defaults changed.
