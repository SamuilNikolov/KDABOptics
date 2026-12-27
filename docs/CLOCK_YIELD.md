# How many shifts can be detected by a common deadline?

**The preferred method changed with the deadline.** Under shared delay with hidden age rising three seconds after a 30 m displacement, immediate correction found 122 of 720 shifts within five seconds. Waiting up to 3.5 seconds for another timestamp found just 15. By eight seconds the counts reversed to 134 and 192.

[All conditions and signed results](metrics/pulse/clock_yield.csv) · [Analysis](../airwatch/clock_yield.py) · [Timing assumptions](CLOCK_WAIT.md)

## Comparison

Repeat the broadside hypothetical state-clock comparison on 360 new draws (7527000–7527359) per direction and condition. Every arm retains 1 Hz snapshots, camera delivery, position loss, the three-second state-clock outage, 100 ms clock noise and the same 16 s episode cutoff. The onset offset refers to the hidden age step relative to displacement. No extra age still includes the outage.

Score releases at most 3, 5 or 8 s after the injected onset and by episode end. Never credit a response initiated before the shift. Require a verified link, right sign, magnitude over 15 m and silence on the matched control for the **entire** episode. A control counts as false even if its release precedes the shift. The CSV reports timely control releases and late ones separately. Paired differences compare each method with immediate Hold over 40 groups of nine draws.

## Shared delay

The first three success columns count both directions out of 720, including missing candidates. The accuracy column requires an estimate within 5 m released by five seconds. False controls use all 360 controls through episode end. Linear refers to the maximum allowed wait for interpolation.

| Age onset | Method | By 3 s | By 5 s | By 8 s | Accurate by 5 s | False controls |
|---|---|---:|---:|---:|---:|---:|
| None | Hold | 15 | 175 | 296 | 104 | 11 |
| None | Linear 1.5 s | 7 | 168 | 280 | 99 | 11 |
| None | Linear 3.5 s | 7 | 170 | 262 | 83 | 5 |
| −3 s | Hold | 13 | 36 | 51 | 23 | 14 |
| −3 s | Linear 1.5 s | 15 | 66 | 101 | 42 | 16 |
| −3 s | Linear 3.5 s | 8 | 115 | 175 | 58 | 10 |
| Same | Hold | 8 | 39 | 149 | 3 | 24 |
| Same | Linear 1.5 s | 1 | 68 | 165 | 25 | 19 |
| Same | Linear 3.5 s | 2 | 96 | 152 | 32 | 16 |
| +3 s | Hold | 13 | 122 | 134 | 51 | 13 |
| +3 s | Linear 1.5 s | 7 | 51 | 156 | 21 | 12 |
| +3 s | Linear 3.5 s | 8 | 15 | 192 | 7 | 13 |

When extra age came later, 20 shifted candidates expired under the longer waiting policy. Expired candidates are included in the missing-candidate count. The final control count stayed at 13 even though waiting deferred every false release beyond five seconds. An apparent reduction measured at five seconds alone would hide the delayed errors.

Under API-only delay and the same late age change, five-second yield fell from 160 to 17 while eight-second yield rose from 180 to 236. A real receiver will not know the onset relationship in advance. No policy is selected using this information. These results still assume an independent timestamp that may be unavailable in practice.

## Reproduction

```powershell
$until = [DateTimeOffset]::UtcNow.AddMinutes(45).ToString('o')
python -B -m airwatch.clock_yield Results/Recognition/weather/screen Results/yield.csv --count 360 --until $until
python -B -m unittest airwatch.test_clock_yield airwatch.test_clock_wait
```

Use a fresh destination. All 480 aggregate rows were checked for nondecreasing counts across deadlines and consistency between timely, later and final responses.
