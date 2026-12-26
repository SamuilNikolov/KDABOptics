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

For the underlying-state failure, see the [matched age experiment](MATCHED_AGE.md). It compares the same apparent along-track shortfall with current and delayed velocity.

## What if the second clock is late or goes offline?

[Release timing and coverage results](metrics/pulse/windows.csv)

We repeated the exact 54 seeds, requiring a unique emission token per accepted update within a rolling six-second window. This removed zero to six repeated emissions per scenario across the 540 input histories. We then held snapshots until 550 ms or 1,000 ms after their polling epoch. Reports arriving after that time receive no extra wait. Both receivers continue delivering evidence during the hold. The original end of the clip and stale cutoffs still apply.

These are paired ablations on the original recordings and timing draws. Each cell shows **false responses / accurate first estimates / accurate by six seconds**. All columns below enforce uniqueness.

| Scenario | Immediate | 550 ms | 1,000 ms | Immediate with 1.5 s coverage |
|---|---:|---:|---:|---:|
| API only | 0 / 382 / 321 | 0 / 389 / 322 | 0 / 386 / 311 | 0 / 366 / 307 |
| Shared queue starts | 1 / 347 / 293 | 0 / 349 / 292 | 0 / 347 / 276 | 1 / 331 / 277 |
| Slow B | 4 / 276 / 223 | 1 / 336 / 276 | 0 / 347 / 272 | 3 / 262 / 209 |
| High loss on B | 8 / 236 / 195 | 10 / 239 / 203 | 11 / 237 / 179 | 4 / 162 / 132 |
| B offline during switch | 80 / 125 / 93 | 79 / 130 / 98 | 77 / 128 / 89 | 2 / 16 / 12 |
| Underlying state gets older | 159 / 76 / 67 | 158 / 74 / 67 | 158 / 72 / 58 | 155 / 75 / 66 |

With slow B, the 550 ms rule produced 276 accurate estimates within six seconds versus 220 for the original preference rule. The gain was **5.19 percentage points** (paired SE 1.00). The 1,000 ms rule had more accurate results overall, but four fewer by the deadline. With ordinary B delivery, the 550 ms rule had almost no effect on the shared queue result. With heavy B loss, both waits produced more false responses.

Coverage requires a paired emission on each side of the estimated boundary. The nearer timestamp to the start of each physical emission is approximated by the earlier of A and B. At the first decision, one such stamp must be within 1.5 seconds before the last pre-change report and another within 1.5 seconds after the first post-change report. We ignore any pair delivered later. The CSV also gives 1 and 2 second limits.

During the B outage this check withheld 78 of 80 false responses, but also 109 of 125 accurate estimates with quiet controls. It would turn most of the outage into an interval of insufficient evidence. A silent detector is a poor substitute for a working clock. We never give credit for silencing the control in order to make a shifted response count. The CSV's paired changes compare with the original preference rule, before enforcing uniqueness.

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

## Try the bundled replay

The offline tool runs the camera-supported check on a single target with two tagged receipt sources. It uses the preference policy and rejects repeated tokens. These examples run on local synthetic fixtures. No receiver, credentials or tile service is needed.

```powershell
python -m airwatch.twin_stream --demo diamond hidden
python -m airwatch.twin_stream --demo diamond hidden --echo
python -m airwatch.twin_stream --demo diamond cancellation
python -m airwatch.twin_stream --demo diamond combined --window short
```

The hidden delay alone gives a quiet result with an independent B. Copy A's timing into B using `--echo` and the first estimate becomes −18.51 m. With an independent B the +25 m cancellation example gives +25.69 m and the −25 m combined example gives −24.30 m. These illustrate how a timestamp can hide or mimic displacement. The fixtures do not estimate performance.

Use `--id TARGET --events local.jsonl` for one local [position stream](POSITION_JOIN.md). Give each `position_receipt` a `data.receiver` value of `a` or `b`. Both receipts and API reports require the same nonnegative integer `data.position_token` for a physical update. It must distinguish different updates from that aircraft. Deliver observations in arrival order on one time base. Supply receipts first at tied times, then reports, frames and ticks. Use `--joined` to inspect the joined reports and their timing metadata instead of the optical estimates.

The default `unique` window processes immediately. The `short` and `long` windows use 550 ms and 1,000 ms. Send ticks at deadlines to reproduce the timing experiment. On a sparse stream, the next tick, frame or report releases eligible snapshots using the actual processing time, so a late tick may change the result. End of file never forces a pending release. Counts and pending totals go to standard error.

The first camera response starts revisions at zero, 1.5 and 3.5 seconds. Each record preserves the first decision, the time the contributing sample was available and the time the result was emitted. Positive `along_m` means ahead. A quiet replay does not certify absence of a discrepancy. This tool does not apply the optional coverage veto.

Add `--age-fit` to include two [experimental camera timing margins](AGE_REPLICATION.md#online-computation). This does not change the original estimate or classify the cause.

## Reproduction

Use a local Cadence836 cache and an unused output filename. The worker resumes complete seeds, checks UTC, free disk space and STOP files in its own and parent folders, and rejects a changed generator.

```powershell
$r = 'Results/Recognition/weather'
$until = [DateTimeOffset]::UtcNow.AddMinutes(45).ToString("o")
python -m airwatch.twin_trials "$r/Cadence836" "$r/Twins" --until $until
python -m airwatch.twin_results "$r/Twins" "$r/twins.csv"
python -m airwatch.window_trials "$r/Cadence836" "$r/Windows" --until $until
python -m airwatch.window_results "$r/Windows" "$r/Twins" "$r/windows.csv"
python -m unittest airwatch.test_twin_clock airwatch.test_twin_window airwatch.test_twin_stream
```
