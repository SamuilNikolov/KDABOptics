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

## Fixed-endpoint experiment

Intermittent862 uses the same 24 synthetic recordings, 12 report draws, measurement index 73 and six-second model as Elevation857. It adds four transport settings from the two examples above, and compares zero, one and two missing slots on exactly the same delivered events. Eight report cases cover four matched pairs. They test ±10 m of height alone, with 2 m/s lateral drift, with 200 ms delay, and opposing a 150 m horizontal shift along the viewing azimuth. All cases include correlated report noise. The 50 m and 200 m horizontal allowances deliberately bracket the larger shift.

The decision at packet 73 is never replaced if missing or unsupported. Attribution requires correct reference correspondence for every camera observation supporting every retained fit. The reference labels remain outside estimation. Only correct signs with verified support and a verified quiet counterpart count as paired. A decision after the 16 s clip boundary remains visible under paired but cannot count under timely_paired. Each report draw reuses the optical recording, so measurements within a clip are correlated.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m airwatch.intermittent_campaign "$r" "$r/Intermittent862" --until $until
python -m airwatch.intermittent_report "$r" "$r/Intermittent862" --publish "$r/Intermittent862Tables"
```

## Results

[Verified tables](metrics/intermittent_862/summary.csv) cover 27,648 windows. Each row below has the same 288 opportunities for a signed 10 m shift with a 50 m horizontal allowance. Missed endpoints stay in the denominator. The three middle columns count paired signs under increasing gap budgets. The last two columns use the two-gap rule.

| Transport | Endpoint absent | Strict | One gap | Two gaps | Paired within 2 m | Paired by 16 s |
|---|---:|---:|---:|---:|---:|---:|
| Prompt, 250 ms | 0 | 195 | 195 | 195 | 145 | 195 |
| Bursty, 250 ms | 43 | 5 | 92 | 135 | 100 | 135 |
| Slow, 250 ms | 236 | 0 | 0 | 0 | 0 | 0 |
| Slow, 800 ms | 23 | 25 | 148 | 165 | 122 | 0 |

With bursty arrivals the two-gap rule produced 145 verified estimates, with 1.31 m median absolute error. Adding lateral drift reduced the paired count from 135 to 128. The slow 800 ms buffer yielded a median decision at 16.46 s, too late for the chosen deadline. A longer hold can improve retrospective recovery while failing every deadline.

With two gaps there were zero verified height signs on unchanged, delay-only and drift-only reports across all profiles. Pure 150 m ground error violated the 50 m assumption and produced 3/215 false signs on prompt arrivals, 2/145 on bursty and 2/181 on slow 800 ms. The gap budget improves availability but cannot validate the horizontal limit. Recheck with `python -m airwatch.check_intermittent`.
