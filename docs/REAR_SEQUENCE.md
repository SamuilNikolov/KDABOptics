# Does a recent engine pair make the next one more reliable?

**On the Bucharest sunset clip, a continuity check rejected three of seven wrong pairs and lost two of twelve correct ones.** It left ten correct, four wrong and five unconfirmed on the 19 scorable frames. In Birmingham it lost two correct pairs and prevented no errors. The evidence favors improving the candidate search before tightening this filter.

[All eight rules](metrics/rear_sequence.csv) · [Causal filter](../airwatch/rear_sequence.py) · [Scoring](../airwatch/rear_sequence_study.py) · [Original review and detector](REAR_PAIRS.md)

## A sparse sequence on two real recordings

Use only the first repeat of each archived spacing search. The same Birmingham template remains fixed. Its own frame is excluded. The filter processes detections chronologically and receives no manual marks or review status. The template was built from the same Birmingham recording, including for checks before the template time. Birmingham is an in-recording development check. Bucharest is a transfer check on a recording we have already examined.

The reviewed samples are roughly 0.80 s apart in Birmingham, with a gap at the template, and 0.96 s apart in Bucharest. Each history starts empty. An accepted proposal requires a previous candidate at a different time within the preceding 2.1 seconds. This witness may itself have been unconfirmed. After an outage, any new strong-enough candidate can start another chain. A proposal never survives just by holding its last location.

The scale test permits a spacing ratio of up to 1.65 raised to elapsed seconds. Motion also limits center travel to 1.25 mean pair spacings per second. Pool tests use the highest scoring eligible current pair from four correlated searches. No proposals from the same frame can confirm one another. These are development settings, with no field calibration.

| Method | Birmingham correct / wrong / withheld | Bucharest correct / wrong / withheld |
|---|---:|---:|
| Full spacing search alone | 17 / 2 / 0 | 12 / 7 / 0 |
| Score at least 0.50 | 16 / 2 / 1 | 9 / 6 / 4 |
| Require compatible spacing | 16 / 2 / 1 | 10 / 5 / 4 |
| Require spacing and center motion | 15 / 2 / 2 | 10 / 4 / 5 |
| Also require a score of 0.50 | 14 / 2 / 3 | 6 / 3 / 10 |
| Allow all four searches with motion | 15 / 2 / 2 | 10 / 8 / 1 |

Each reported pair must put both centers within 10% of the manually reviewed separation. A single reviewer left nine other frames unscored. The motion test accepted three of those four Birmingham frames and four of five Bucharest frames. On the two clips combined, three of the six incorrect motion outputs relied on an unscorable earlier sample. Review status is available only for diagnosis.

Even a perfect selector among the four saved winners could recover at most 18/19 Birmingham and 13/19 Bucharest pairs. The pool increased incorrect Bucharest matches from seven to eight. A single winner per search discards other spatial candidates. The next check should retain distinct local peaks across exposures and measure the remaining gap. This test establishes neither continuous video tracking nor speed, altitude, aircraft identity or a radio discrepancy.

## Reproduction

```powershell
python -B -m airwatch.rear_sequence_study Results/axial.sqlite Results/rear-sequence.sqlite Results/rear_sequence.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_rear_sequence
```

The local version 1 archive verifies the original geometric scores, stores the source hash and records 376 decisions from 47 frames across eight methods. Join `results` to the parent calls on source, frame, grid equal to mode and repetition zero. The witness is keyed by source, time in seconds and grid. A missing prediction stays separate from an uncertain manual label. The repeated methods and samples share two recordings. Only aggregate counts are published.
