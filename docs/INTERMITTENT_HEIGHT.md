# Elevation with intermittent 5 Hz reports

The [combined replay](TRACK_STREAM.md) lost every six-second height estimate in two examples despite receiving 71 or 74 of 80 reports. A separate local adapter tests whether a *missing report* can be tolerated without substituting a position. Explicit invalid positions, ambiguity, broken optical fits, camera changes and epoch resets still discard history. The earlier CLI is unchanged.

```powershell
$r = "Results/Recognition/weather"
python -m airwatch.intermittent_height --events "$r/AxisExample852/events.jsonl" --id S04 --hold-ms 250 --gaps 1
```

Each estimate uses 25–31 actual measurements in a 6 ± 0.1 s span, with 30 nominal intervals. Every individual separation must be within 60 ms of one, two or three 200 ms periods, subject to the chosen gap budget (0, 1 or 2 consecutive absent reports). The tolerance covers observed ~50 ms scheduling jitter on the development S04 clip. Slot counts are inferred from timestamps. The method assumes a known stable nominal cadence. It does not recover missing endpoints or process measurements retrospectively after the arrival deadline.

Each retained report has its own two-second optical fit across the timestamp, with overlapping exposure support. Compare `stamps_s`, `missing_slots`, `max_gap_s` and `decision_s` to audit each result. All retained timestamps enter the same [correlated noise and horizontal sensitivity model](ELEVATION.md) as before. No horizontal uncertainty cap is selected automatically. A successful fit still depends on the earlier association, even if the target has moved well away from the latest report.

## Two development examples

Same arrivals and target IDs as the [track benchmark](TRACK_STREAM.md). Zero-gap results matched all original height fields for all 484 released reports across eight replays. The two recordings had identical counts per row, shown **per recording**.

| Profile | Hold (ms) | Released | Strict fits | Allow one missing | Allow two missing |
|---|---:|---:|---:|---:|---:|
| Prompt | 250 | 80 | 39 | 39 | 39 |
| Bursty | 250 | 71 | 0 | 28 | 30 |
| Slow | 250 | 17 | 0 | 0 | 0 |
| Slow | 800 | 74 | 0 | 31 | 33 |

These are overlapping estimates, not independent trials. The table measures availability only. A larger buffer trades latency for coverage. The gap rule alone could not fix a 250 ms budget on the slow profile.
