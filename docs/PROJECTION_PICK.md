# Which frame supplied the observation?

In 240 of 37,823 simulated report matches (0.63%), the nearest recorded frame lacked a measurement on the selected track but a different frame supplied one within 50 ms. These pairs occurred in **200 of 11,102 usable control windows** (1.80%). In contrast, the [missing observation count](PROJECTION_SUPPORT.md) of 739 reports concerns updates for which no frame on the selected track qualified. The two counts refer to different updates.

[Aggregate counts](metrics/projection_pick.csv) · [Calculation](../airwatch/projection_pick.py) · [Tests](../airwatch/test_projection_pick.py) · [Proposed field procedure](ROOFTOP_TRACK.md)

## Original comparison

The audit uses the original Guarded tracks and age estimates. All nine simulated passages shared motion with detector development. The 96 report histories per passage repeat across its views and renderings. Counting each occurrence describes the original comparison. It does not give the prevalence on independent flights.

For every retained update after selection, take the scheduled receipt time less the shared age estimate. Search the recorded frames from the end of selection to receipt for the closest time to this request. Repeat on the selected track alone. Prefer the earlier frame on a tie. Neither search uses the reported coordinates. Count a different frame only when the second search succeeds within 50 ms and supplies a different index. The recording inventory here uses the retained common exposure schedule of the two cameras. This retrospective calculation uses nominal times. The independent intervals required for the proposed field study were unavailable.

| Frame selection in a window | Windows | Matched pairs | Control warnings | Quiet controls | Forward gains | Forward losses | Rightward gains |
|---|---:|---:|---:|---:|---:|---:|---:|
| No pair | 4,451 | 0 | — | — | — | — | — |
| One pair, same frame | 287 | 287 | — | — | — | — | — |
| Usable, all frames the same | 10,902 | 36,871 | 750 | 10,152 | 918 | 50 | 10,152 |
| Usable, at least one different frame | 200 | 665 | 6 | 194 | 2 | 1 | 194 |

All shifts above were 25 m. The report masks agree across both shifts and the control. A gain is a new warning on a quiet control, and a loss is the reverse. All 287 single pairs used the nearest recorded frame. None contributed to a score. A different frame was earlier in 97 pairs and later in 143. Of the 143 later frames, 23 were equidistant from the request with the earlier recorded frame missing from the track. The other 217 differences increased the absolute separation from the request. The error relative to the [actual simulated epoch](PROJECTION_CLOCK_AUDIT.md) can move in either direction.

The 200 windows with a different frame contributed two of the 920 new forward warnings. Restricting the descriptive count to the other 10,902 usable windows leaves 918 forward and 10,152 rightward gains. This comparison conditions on the entire original window. It does not estimate what would happen if the affected reports were dropped and the score recomputed. The groups may differ in geometry, rendering and track continuity.

## Reproduce

~~~text
python -B -S -m airwatch.projection_pick
python -B -S -m unittest airwatch.test_projection_pick
~~~

The public check reconciles the five count rows, including the empty single-pair category, against [availability](metrics/projection_support.csv), [clock agreement](metrics/projection_clock_audit.csv) and [isolated observations](metrics/projection_epoch_support.csv). It checks the partition and warning totals. Reconstructing the assignments themselves requires the original private archives.

~~~text
python -B -S -m airwatch.projection_pick --replay Results/report-projection.sqlite Results/pixel-clock.sqlite Results/new_pick.csv
~~~

The optional replay opens both archives read-only, checks every selected index and the three report masks, and requires a new output file. The 30 Hz search uses the original tolerance of 0.1 ns for numerical ties. An independent enumeration of nearby frame slots reproduced all 37,823 selected indices, 240 differences, 23 ties and 200 affected windows. No records or per-flight identifiers enter the aggregate file.
