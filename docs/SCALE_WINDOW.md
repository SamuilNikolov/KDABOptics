# Narrowing the engine landmark search

**On the sunset recording the adaptive search cut median search time from 42 to 3.9 ms.** It also lost four of the 17 reviewed frames that had a usable landmark pair in the full candidate set. Two fewer confirmed winners were correct. Keep the [two-worker full search](PEAK_WORKERS.md) as the stronger reference where resources permit.

[Both timing repeats](metrics/scale_window.csv) · [Policy](../airwatch/scale_window.py) · [Study](../airwatch/scale_window_study.py) · [Review criteria](REAR_PEAKS.md)

## Cost and coverage

Each row summarizes two passes through the same recording. Time ranges cover the two per-pass measurements. Correct, wrong and withheld count each scorable exposure once because outcomes were identical across the two runs. A possible result requires at least one refined candidate with both engine centers within 10% of the reviewed spacing. The temporal tracker uses the unrefined winners and requires three linked exposures. Refinement and labels are only used for scoring.

| Recording | Search | Full scans per pass | Median ms | p95 ms | Possible / 19 | Confirmed correct / wrong / withheld | Late per pass |
|---|---|---:|---:|---:|---:|---:|---:|
| Birmingham | All 17 | 276 | 30.5–33.1 | 33.2–36.7 | 18 | 15 / 2 / 2 | 0 |
| Birmingham | Alternate nine | 0 | 18.1–19.5 | 19.8–21.5 | 15 | 12 / 4 / 3 | 0 |
| Birmingham | Nearest ±1 | 61 | 1.9 | 31.7–33.8 | 17 | 15 / 2 / 2 | 0 |
| Birmingham | Nearest ±2 | 34 | 2.9 | 31.0–33.2 | 17 | 15 / 2 / 2 | 0 |
| Bucharest | All 17 | 553 | 42.2–42.3 | 45.1–46.7 | 17 | 11 / 2 / 6 | 553 |
| Bucharest | Alternate nine | 0 | 24.7 | 27.0–27.3 | 16 | 7 / 1 / 11 | 0–2 |
| Bucharest | Nearest ±1 | 132 | 2.8 | 43.6–43.8 | 13 | 9 / 2 / 8 | 112–120 |
| Bucharest | Nearest ±2 | 83 | 3.9 | 42.7–43.3 | 13 | 9 / 2 / 8 | 74–75 |

Search times include candidate selection and spatial suppression on one CPU worker. Decoding, resizing, tracking, refinement and display are outside the timer. The late column replays a serial queue at the original presentation times, with a budget of one median frame interval, 67 ms or 40 ms. All 553 Bucharest full-search results missed that queue deadline in both passes. Only 453 and 492 individual searches exceeded the budget. Backlog matters. Both local rules produced eight timely confirmed correct results there. Hardware load varies across experiments.

## Protocol

Each adaptive policy uses its own previous winning spacing to choose the nearest log scale. Refresh all scales every fifth frame for ±1 and every tenth for ±2. Also refresh after a gap over 180 ms, no candidate or a score below 0.40. Rotate method order per frame, reverse method and recording order in the second block, and warm up once per clip per block. Use 480 px grayscale images. Exclude the template seed. There are 829 distinct exposures in two recordings, 38 scorable reviews and nine uncertain reviews. Neither the repeated timings nor individual frames represent additional flights.

The first attempt stopped on a stored-coordinate mismatch. Following the earlier repeatability audit, preserve both the comparison to the concurrent full winner and the comparison to the archived winner. Three unreviewed Bucharest winners differed from the archive in each full pass, all with scores at or below 0.201. The narrowed ±2 search differs from the concurrent full winner on 107 Bucharest frames and 13 Birmingham frames per pass.

## Reproduce

```powershell
python -B -m unittest airwatch.test_scale_window
python -B -m airwatch.scale_window_study Results/axial.sqlite Results/peaks.sqlite Results/bhx.webm Results/bbu.ogv Results/scale-window.sqlite Results/scale_window.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The local v1 archive retains all 6,632 trials with source, block, rule, frame, release time in seconds, measured milliseconds, ordinal, reason, scale bit mask, confirmation, score, spacing in pixels and coordinate-change flags. Join candidates and post-hoc reviewed errors by trial key and rank. A set bit selects the corresponding zero-based entry in the original spacing grid. The source review distinguishes missing labels from withheld decisions. An independent pass reproduced all scale masks from preceding scores, gaps and spacing and reconciled confirmed outcomes.
