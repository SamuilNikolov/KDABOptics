# Tracking alternative engine pairs in real video

**On the Bucharest sunset recording, requiring the highest scoring pair to agree across three consecutive exposures cut wrong outputs from seven to two.** It also withheld one correct output, leaving 11 correct, two wrong and six withheld on the 19 scorable frames. More candidates improved the best possible coverage, but the tracker did not reliably pick them.

[Paired counts and costs](metrics/peak_study.csv) · [Spatial alternatives](../airwatch/rear_peaks.py) · [Causal selector](../airwatch/peak_track.py) · [Prior sparse test](REAR_SEQUENCE.md)

## All intervening frames, same reviewed samples

Process both sequences at the original clip cadence, at 480 px width. The fixed Birmingham template frame supplies the reference and is excluded from tracking and evaluation. This leaves 276 Birmingham and 553 Bucharest frames. The reconstructed top candidate matches the archived coordinates on all 47 reviewed non-template frames. Each of the two engine centers must fall within 10% of the reviewed separation. The detailed table includes the stricter 5% result.

| Method | Birmingham correct / wrong / withheld | Bucharest correct / wrong / withheld |
|---|---:|---:|
| Frame winner | 17 / 2 / 0 | 12 / 7 / 0 |
| Winner confirmed over three frames | 15 / 2 / 2 | 11 / 2 / 6 |
| Best current path among 4 candidates | 17 / 2 / 0 | 12 / 7 / 0 |
| Best current path among 12 candidates | 17 / 2 / 0 | 12 / 7 / 0 |
| Confirmed path among 12 candidates | 16 / 2 / 1 | 11 / 6 / 2 |

The 12-candidate pool contained an acceptable pair on 18/19 Birmingham and 17/19 Bucharest frames. That upper bound uses the annotations to pick a candidate. The automatic 12-path selector changed the top choice on 120 of 553 Bucharest exposures. Only two changes fell on scorable frames, and both remained wrong. All seven original Bucharest mistakes had over 10% absolute spacing error. An independent estimate of apparent aircraft size could help.

The winner confirmation rule also withheld all five uncertain Bucharest reviews and three of four uncertain Birmingham reviews. Those outcomes have no accuracy label. The same reviewer, template and clips recur across studies. Birmingham includes observations from before the template was made. Bucharest is a previously examined transfer clip. These are optical landmarks only. The footage lacks surveyed camera geometry, independent flight positions and synchronized radio data for this test.

## How selection works

1. Search the same 17 spacings on every frame. Mask a five-pixel radius in each rescaled response map after each selection, up to eight per scale. Merge near-duplicates across scales when center distance is below 0.18 mean spacings and absolute log spacing ratio below 0.24. Retain up to 12.
2. Track each current candidate separately using only the previous frame's paths. Require a compatible center and spacing, cap the transferred score at 0.18 before time decay and subtract a motion penalty. Each frame may start a new path. A missing frame of candidates or gap over 180 ms breaks continuity.
3. Report a current candidate, optionally requiring three linked exposures. Annotate only after all decisions for that recording are fixed. Memory constants of 80, 200 and 500 ms yielded the same reviewed counts. No frame is manually reinitialized.

On one CPU worker the candidate search took a median 34.4 ms in Birmingham and 42.7 ms in Bucharest. The latter exceeded its 40 ms source period on 508/553 frames. The 12-path selection alone took under 0.06 ms at p95. This sequential replay excludes decode, resize, storage and display from detector time. The current dense search cannot sustain the sunset clip rate on this run.

## Reproduction

```powershell
python -B -m airwatch.peak_capture Results/axial.sqlite Results/bhx.webm Results/bbu.ogv Results/peaks.sqlite --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m airwatch.peak_study Results/axial.sqlite Results/peaks.sqlite Results/peak-study.sqlite Results/peak_study.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_peak_track airwatch.test_rear_contrast
```

Use the [earlier detector archive](REAR_PAIRS.md). Version 1 stores source and code hashes, clip timestamps in seconds, dimensions, spacing grid, scores, pixel endpoints, relative errors and compute time in ms. Join by source, frame and rank. Join a path to its parent by source, mode, parent frame and parent rank. There are 9,948 candidates, 44,766 path states, 5,803 decisions across seven rules and 456 candidate scores on 38 scorable frames. A NULL review denotes an intervening frame and a NULL decision rank means no output. The 829 exposures come from just two recordings.
