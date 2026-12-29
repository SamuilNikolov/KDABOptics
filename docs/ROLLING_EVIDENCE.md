# How quickly can the camera comparison respond at 1 Hz?

**With sparse independent timing, a five-report window confirmed a +25 m shift twice in a row in 2,080 of 3,840 histories. It also gave 2,244 wrong answers at the first changed report.** Requiring current corroboration cut those initial mistakes to 63, but sustained detections fell to 1,101. The confirmed cases took a median of about four seconds under either rule. A median computed only from successful cases hides the difference in missed events.

[All time-to-response counts](metrics/rolling.csv) · [Causal rules](../airwatch/rolling_evidence.py) · [Simulator](../airwatch/rolling_study.py) · [Final-report study](TRANSITION_CLOCK.md)

## A continuous schedule with a clock change

Use the [measured stereo completion times](PACED_STEREO.md) of the one-pair pipeline and [4 m optical correction](ROTATING_ANCHOR.md). At each nominal second from 2 through 14, use the latest eligible camera state available by receipt plus 50 ms under the [receiver join](RECEIPT_CLOCK.md). The clock includes detection and grouping. Geometry corrections and comparison logic are offline.

At the seventh report add 500 ms of **unreported age** to all remaining positions. At the same opportunity either begin or remove a ±25 or ±40 m displacement along the runway. No displacement is the control. These are simulated report changes, with no RF transmission. The two decisions before the change use the first two complete five-report windows. The seven after the change include the first affected report.

Keep every draw, including missing observations and failures. Each decision needs three usable reports among the last five. A direction requires the entire displacement interval at or beyond ±20 m. The other labels are inside, unresolved and missing. The target after onset is the injected direction. After recovery it is inside. A sustained response is recorded on the **second** consecutive correct decision. A missing or unresolved decision breaks that run. All 3,840 histories stay in the denominator. The 15 recordings reuse five passages under three skies. The same 256 timing and error draws are paired across all recordings.

## Sparse independent timestamps

Each independent position time has up to 50 ms error and is missing with probability 0.40. Reserve an additional 0–1 s of possible age separately for each missing timestamp. All counts are histories. Medians are conditional on a sustained response and include the 50 ms budget.

| +25 m onset | Wrong on first report | Ever correct | Sustained | No sustained response | Median seconds |
|---|---:|---:|---:|---:|---:|
| Window | 2,244 | 2,388 | 2,080 | 1,760 | 4.05 |
| Current alone | 63 | 3,076 | 1,696 | 2,144 | 3.05 |
| Current and window | 63 | 2,329 | 1,016 | 2,824 | 4.05 |
| Current and immediately previous | 19 | 1,710 | 627 | 3,213 | 3.06 |
| Current and either previous or window | 63 | 2,362 | 1,101 | 2,739 | 4.05 |
| Current and most recent decisive vote of prior two | 40 | 2,145 | 950 | 2,890 | 3.06 |

The window uses medians with three or more timestamps, requires agreement with two, and retains per-report age reserves below two. The current vote uses just the newest interval once the three-report support condition is met. It cannot issue on a missing final observation. A vote from the window can include the current report.

For −25 m the window sustained 1,913 detections and made 2,378 initial errors. The either rule sustained 1,018 with 119 initial errors. In the +25 m recovery test the window made 1,354 initial errors versus zero for the either rule. On the 1,645 histories where both methods correctly reported the preceding shift at least once without a contradictory decision, they sustained 1,437 and 1,104 recoveries respectively. Calling a recovery without prior evidence of the shift can overstate performance.

## Why clock provenance matters

* With reliable independent timing throughout, the window sustained 2,673 forward detections. With the primary timestamp alone it sustained **zero**. The corresponding unchanged-position controls produced at least one wrong direction in zero versus 800 histories.
* With independent tags unavailable for the first three changed positions, the window sustained 2,187 detections at a conditional median 5.05 s. Its initial decision remained wrong in 3,145 histories.
* With the sparse independent timestamp moved 500 ms earlier only at the change, current-only comparisons gave 538 false directions on unchanged positions. The either rule gave zero. When the second clock instead repeated the stale primary epoch, that same rule produced 678 histories with a false direction and no sustained forward detections.

These trials establish a tradeoff between response time, stale decisions and withholding evidence under the modeled faults. They cannot identify the cause of a mismatch or establish an operational alarm threshold. Test camera measurement at the actual [reported position epoch](EPOCH_PATH.md) separately.

## Reproduce and analyze

The [distinct report study](DISTINCT_REPORTS.md) compares two separate packet votes with repeated windows, including gaps and displacements just inside the threshold.

```powershell
python -B -m airwatch.rolling_study Results/rotating.sqlite Results/paced.sqlite Results/rolling.sqlite
python -B -m airwatch.rolling_report Results/rolling.sqlite Results/rolling.csv
python -B -m unittest airwatch.test_rolling_evidence
```

Use the parent recording and timing archives locally. Seed 458081 drives ±8 ms receipt jitter, 0–800 ms base age, independent ±50 ms primary and auxiliary timing errors, ±20 ms constant camera offset per draw, 15% loss probability and 3 m standard deviation correlated station error. There were 49,920 packet opportunities. Of these, 8,055 were lost, 100 lacked a recent camera exposure, 8,461 had no fit and 33,304 were used.

The version 1 database retains metadata, recording and take keys, outcome reasons, simulated epochs, stamped and completion times, position, noise and speed. Distances are metres, times seconds and speeds metres per second. Match by ID and draw across the 207,360 scenario rows in `responses`. Each method stores nine ASCII bytes in time order. B and A mean behind and ahead, I inside, U unresolved and M missing. Join byte index zero to packet index four. Byte index two starts the post-change period. Local packet rows preserve the unshifted station. Only the counterfactual shifts vary by event.

The public table reports cumulative hits by opportunity, paired changes versus the window, and counts on common pre-change evidence. A censored case has no sustained hit within seven opportunities. A reversion is a contradictory decision after confirmation. The onset-only control column excludes any history that already gave the target direction in the matched no-shift replay. One separate scalar implementation reproduced 393,660 decisions on 7,290 scenario timelines. Keep all individual histories and provenance local.
