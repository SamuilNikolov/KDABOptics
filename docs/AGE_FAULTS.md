# What if the second clock is wrong too?

At 1 Hz, an auxiliary age that missed only **one tenth of a 1.5 s delay** cut forward 25 m confirmations from 2,052 to 620 in 3,840 simulated histories. The zero-shift controls still gave zero false directions. Checking for false alarms on an undisplaced flight alone would miss this failure.

[Aggregate comparisons](metrics/age_faults.csv) · [Timing assumptions](FRESHNESS_CASES.md) · [Fault schedules](../airwatch/age_faults.py) · [Replay](../airwatch/age_fault_study.py)

## Timing errors can reverse the answer

These are the same five KDAB passages, each rendered in three skies and repeated with 256 common timing and noise draws. Use the two-in-three independent vote rule with the original sparse auxiliary channel. All rows include 3,840 scheduled histories. Each count records at least one confirmation during the seven scored reports.

| Hidden age | Auxiliary behaviour | False direction at 0 m | False direction at −15 m | Correct at +25 m | Backward at +25 m |
|---|---|---:|---:|---:|---:|
| 500 ms | Independent | 0 | 40 | 2,140 | 0 |
| 500 ms | First reading 500 ms short | 0 | 45 | 2,017 | 0 |
| 500 ms | First three missing | 0 | 9 | 1,419 | 0 |
| 500 ms | Always 100 ms short | 0 | 328 | 1,112 | 0 |
| 500 ms | Half the delay omitted | 10 | 1,780 | 127 | 0 |
| 500 ms | Entire delay omitted | 611 | 2,839 | 0 | 0 |
| 1,500 ms | Independent | 0 | 58 | 2,052 | 0 |
| 1,500 ms | Tenth omitted | 0 | 856 | 620 | 0 |
| 1,500 ms | Half omitted | 2,370 | 2,854 | 0 | 192 |
| 1,500 ms | Entire delay omitted | 2,854 | 2,854 | 0 | 2,173 |

At 1.5 s with full sharing, **895 histories even classified a +40 m displacement as backward**. Requiring three votes in four reduced that count to 538 but still gave a false direction on every zero-shift history that issued a decision (1,710). Repetition cannot correct a common reference error. Withholding every auxiliary reading after onset eliminated all decisions and all support. No reception quality changed.

An overestimate matters too. With 500 ms hidden age and auxiliary readings 100 ms too long, correct −25 m confirmations fell from 1,929 to 955 and the false count at +15 m rose from 247 to 615. Negative reported ages are retained as noisy readings. No clipping, reordering or rejection is applied.

## Paired design and reproduction

The source is the [timed moving-camera experiment](FRESHNESS_CASES.md#repeat-and-analyze). Reuse all ages, packet losses, detector completion times, report coordinates and optical estimates. Change only the supplied auxiliary age from opportunity seven onward. A constant short or long bias is additive. A shared delay removes the stated fraction of each packet's hidden age, including during the intermittent schedule. Independent jitter remains. The first-reading and gap tests affect fixed opportunities, even if those tags were already absent. Controls use unchanged auxiliary readings. The estimator never receives the fault or the simulated position. This is a sensitivity analysis of assumptions, with no measured field fault frequencies.

```powershell
python -B -m airwatch.age_fault_study Results/freshness-cases.sqlite Results/independent.sqlite Results/age-faults.sqlite Results/age_faults.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_age_faults
```

The local v1 archive contains 44 timing conditions and 1,980 decision arrays. Join ages and decisions by profile, peak milliseconds and fault, then join to the hashed parent by take and schedule. Error and observed age arrays use compressed float64 seconds (256 draws by 13 receipts). Missing error means a forced outage, missing observed age includes natural tag loss. Check the source status separately for packet and camera availability. Use the [screen decoder](../airwatch/screen_study.py) for signed packet and confirmation codes. Unchanged trials must match all parent decisions and every trial must match the pre-change decisions. CSV differences are paired against the clean auxiliary reading at the same primary delay, rule and shift. Inside ±20 m the target category is inside. Wrong includes any different decisive category, even an inside decision for a large displacement. Use the ahead and behind columns for reversals. Only aggregates are published.
