# Two receiver timestamps for a single 1 Hz feed

The [receipt spacing study](PULSE_CLOCK.md) found that shared queue onset often resembles packet loss. This follow-up tests whether a second, independently timed observation of the **same position update** can recover the camera check. It also tests when a second timestamp provides no independent evidence.

## What the extra clock bought

When A and the API began sharing a queue, the preference rule reduced false responses from **136 to 1 in 540 controls**. It increased correctly signed estimates within 5 m from **87 to 347 in 1,080 shifts**. Most of the gain came from having a clean second timestamp. B alone already gave 323 successes and one false response. The preference rule gained 2.22 percentage points over B alone (paired SE 0.78) and 24.07 points over A (SE 1.58).

In the same condition 293 shifts met the accuracy requirement within six seconds of onset. At the later revision, 359 shifts met it without the six-second limit. A large majority of shifts still fail this strict check. Missing responses remain in the denominator.

Each cell gives **false responses / accurate first estimates**. Smaller first numbers and larger second numbers are better. See [all six methods and paired comparisons](metrics/pulse/twins.csv).

| Timing condition | A | B | Earliest | Prefer |
|---|---:|---:|---:|---:|
| API only | 0 / 340 | 1 / 323 | 0 / 382 | 0 / 382 |
| Shared queue begins | 136 / 87 | 1 / 323 | 1 / 292 | 1 / 347 |
| Shared queue clears | 78 / 70 | 1 / 315 | 4 / 251 | 0 / 323 |
| Irregular emissions | 125 / 85 | 0 / 302 | 2 / 268 | 0 / 327 |
| High loss on A | 100 / 60 | 1 / 323 | 1 / 314 | 1 / 348 |
| One-period delay | 209 / 41 | 0 / 324 | 4 / 248 | 0 / 344 |
| High loss on B | 136 / 87 | 0 / 127 | 34 / 164 | 8 / 233 |
| Slow B | 136 / 87 | 0 / 87 | 8 / 195 | 3 / 271 |
| B clock 160 ms early | 136 / 87 | 2 / 275 | 9 / 219 | 2 / 274 |
| B offline during switch | 136 / 87 | 0 / 10 | 82 / 124 | 81 / 124 |
| Copy of A | 136 / 87 | 118 / 81 | 135 / 89 | 135 / 89 |
| Underlying state gets older | 155 / 73 | 151 / 76 | 159 / 76 | 159 / 76 |

The last three conditions matter for a rooftop pilot. The preference rule can still trust a delayed A while B is offline. B alone gives only ten successes in that outage, so its zero observed false responses offer little reassurance. A second copy of A or an independent capture of the same old state cannot supply the missing time of measurement. The results support testing independent capture timestamps with documented provenance. They cannot establish spoofing or jamming.

The carry rule can occasionally accept the same physical emission via two different snapshots when a receipt is missing and the two inferred epochs differ. The follow-up explicitly checks uniqueness before release.

## Protocol

Replay ten held A320neo and DA62 synthetic recordings with 54 new timing seeds, 794007 through 794060. The same scene, API polling opportunities, delivered camera rays, state errors, receiver losses and displacements are shared across methods within each condition. Arms are unshifted, +25 m and −25 m along motion. The imposed displacement starts two seconds before, at, or two seconds after a queue change. A history lasts up to 16 seconds. We measure one first response per history.

The simulated API polls once per second with 15% loss, variable arrival delay and duplicates. Receivers A and B observe nominal 2 Hz emissions. We assume a known aircraft and an opaque identifier that links the same update across all three paths. The identifier carries no coordinates. Both receivers ordinarily lose 15% of emissions independently. The second clock has a constant residual offset drawn uniformly within ±25 ms. Its delivery includes 40 ms plus a lognormal delay with 65 ms median and occasional 600 ms spikes.

Receiver A can share an extra 160–640 ms pre-stamp queue with the API. Receiver B ordinarily observes the emission independently. The simulation supplies paired receipt opportunities to the online merger even if an API report is lost. B-only emissions that never reach either A or the API cannot affect an exact token match or a paired difference and are omitted. The implementation consumes timestamp observations in delivery order. A receipt reaching the merger after a report cannot retroactively change the decision for that report.

## Methods

| Method | Which delivered stamp is eligible? | Missing match |
|---|---|---|
| a | A alone | Carry recent lag |
| b | B alone | Carry recent lag |
| earliest | Earlier of the available receipts | Carry recent lag |
| paired | Earlier receipt only when both are available | Carry recent lag |
| prefer | Earlier receipt when paired, with a preference for unpaired observations described below | Carry recent lag |
| direct | Earlier of the available receipts | Skip |

Prefer keeps the last three complete receipt differences delivered within 2.5 seconds. When the absolute median difference exceeds 90 ms, it ignores a lone observation from the apparently later receiver. The estimate of lag can still carry over from a recent matched update using the [existing bridge](POSITION_JOIN.md). None of these rules sees the correct clock, case, onset, control arm or camera association label. The two single-receiver comparisons matter because the second receiver alone might already solve the problem.

## Stress cases

* Normal delays the API alone. Queue starts a shared delay on A and the API. Clear removes one. Renewal queue uses random ±100 ms interval changes. Missed queue drops 40% of A observations. Alias makes the queue exactly one emission period.
* Sparse loses 55% on B. Slow replaces B's fixed 40 ms delivery component with 800 ms. Offset sets B's clock 160 ms early. Outage removes B observations during clip seconds 5–10. All four retain the queue fault on A.
* Echo produces a second copy of A's timestamp with added noise, loss and delivery delay. State age makes the underlying position and velocity older while both reference schedules remain intact. Neither scenario has an independent observation of the age change.

## Scoring

Each scenario has 540 unshifted controls and 1,080 shifts. A control counts as false if it responds at all. Success requires a verified camera link, response after onset, correct initial sign, absolute error within 5 m and a silent control for that method. Both signs and misses remain in the denominator. We score the first estimate and the latest accepted estimate up to 3.5 seconds later. The later estimate can be unchanged. The within-six-seconds column uses the first estimate and measures time from the imposed shift.

The CSV also reports accurate counts before requiring control silence, accepted reports, exact matches and paired differences in percentage points against A and B. A negative difference for false responses indicates improvement. Standard errors cluster all arms and clips by timing seed. These tests reuse footage. They measure sensitivity to synthetic clocks and dropout, not deployment performance.

## Reproduction

Use a local Cadence836 cache and an unused output filename. The worker resumes complete seeds, checks UTC, free disk space and STOP files in its own and parent folders, and rejects a changed generator.

```powershell
$r = 'Results/Recognition/weather'
$until = [DateTimeOffset]::UtcNow.AddMinutes(45).ToString("o")
python -m airwatch.twin_trials "$r/Cadence836" "$r/Twins" --until $until
python -m airwatch.twin_results "$r/Twins" "$r/twins.csv"
python -m unittest airwatch.test_twin_clock
```
