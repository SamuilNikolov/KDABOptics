# What the real-video tracker can deliver on time

**On the sunset clip, processing every frame on one worker produced 32 on-time correct landmark pairs in 114 scored opportunities. Two workers delivered 66.** Those 114 repeat the same 19 scorable reviews over six timing blocks. Both configurations produced the same underlying pair choices when allowed to finish every frame.

[Delivery breakdown](metrics/peak_cadence.csv) · [Queue simulation](../airwatch/peak_cadence.py) · [Tracker replay](../airwatch/cadence_study.py) · [Measured detector service](PEAK_WORKERS.md)

## Backlog and dropped observations

These results use the three-exposure winner confirmation rule. Each output has one source period from its original exposure. In Bucharest the period is 40 ms. The table counts all 3,318 measured frame opportunities per policy for timing and the reviewed subset for correctness. A withheld result has no confirmed pair. An unscored or skipped frame never becomes a correct output.

| Workers and waiting policy | Frames skipped | Frames late | Delivery p95 (ms) | On-time correct | On-time wrong | On-time withheld | Late or skipped reviews |
|---|---:|---:|---:|---:|---:|---:|---:|
| One, queue all | 0 | 1,998 | 2,366.76 | 32 | 4 | 9 | 69 |
| One, newest waiting | 69 | 1,834 | 74.07 | 34 | 4 | 12 | 64 |
| One, drop while busy | 854 | 857 | 45.81 | 38 | 5 | 15 | 56 |
| Two, queue all | 0 | 0 | 25.69 | 66 | 12 | 36 | 0 |
| Three, queue all | 0 | 0 | 21.78 | 66 | 12 | 36 | 0 |

The serial queue's four on-time errors exclude eight additional wrong outputs that arrived late. Faster processing made those errors visible too. With two workers, reporting the first candidate without confirmation would have delivered 72 correct and 42 wrong. In Birmingham all workers stayed inside the longer 66.73 ms period. Confirmation yielded 90 correct, 12 wrong and 12 withheld in 114 scored opportunities. The two clips have different geometry and cadence.

## Assumptions

Replay each measured search duration at its recorded exposure time. A busy worker either queues everything, retains just the latest waiting exposure or discards arrivals until free. Scale workers cooperate on one image at a time. Update movement history only from processed exposures using their capture times. A late frame still updates the tracker. No late location is carried forward as an on-time answer.

These are counterfactual schedules over fixed search costs. Decoding, display and tracker compute cost are excluded and system load could change under a different queue. The measurements concern localization of engine exits in real video. Position truth and reliable flight identity are unavailable for these clips.

## Reproduction

```powershell
python -B -m airwatch.cadence_study Results/workers.sqlite Results/peaks.sqlite Results/axial.sqlite Results/peak-cadence.sqlite Results/peak_cadence.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_peak_cadence
```

The local archive preserves 44,766 admission outcomes and 313,362 decisions with source hashes. Join by source, block, worker count, policy and frame, adding mode for the detector rule. Rebuild candidates from the frozen [peak archive](REAR_PEAKS.md) and the measured exceptions. The full queue must reproduce all original choice ranks and reasons. Time fields are milliseconds from the first processed input's release. Skipped frames have no start or finish. The CSV includes the nine uncertain original reviews separately and repeats the timing columns across rules. Do not sum those columns over modes.
