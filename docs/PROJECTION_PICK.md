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

## Requiring the nearest recorded frame

We repeated the comparison after excluding each report for which the selected track lacked an observation on the nearest recorded frame. We kept the earlier frame on a tie. After this exclusion we recomputed the norm of the mean residual vector for every window with at least two remaining pairs. Each window used the same report indices in the control and both displaced conditions under each rule. Report membership could change between rules.

| Quantity | Nearest on track | Nearest recorded frame required |
|---|---:|---:|
| Matched pairs before screening | 37,823 | 37,583 |
| Usable windows out of 15,840 | 11,102 | 11,055 |
| Warnings in the unshifted control | 756 | 755 |
| Unshifted warning rate per usable window | 6.81% | 6.83% |
| Quiet controls | 10,346 | 10,300 |
| Warnings at 25 m forward | 1,625 | 1,624 |
| Forward gains | 920 | 919 |
| Forward losses | 51 | 50 |
| Rightward gains | 10,346 | 10,300 |

Of the 200 affected windows, 47 became unusable and 153 retained at least two pairs. The 47 included three control warnings, two forward warnings and 44 rightward gains. None had a forward gain. Among the 153 rescored windows, only two changed any decision. Each went from three pairs to two.

* In one window the control and forward shift both changed from quiet to a warning.
* In the other, only the control changed from quiet to a warning. The forward warning persisted, so it ceased to be a gain.

Both rightward warnings persisted but ceased to be gains. Thus 44 of the 46 fewer rightward gains followed from loss of coverage and two from new control warnings. The net decrease of one control warning also combines a loss of three windows with two new control warnings. New and lost warnings **between shifts** use identical reports. Changes **between frame rules** can arise from different reports.

This retrospective check addresses a specific decision about accepting a nearby detection. The simulated time requests, optical tracks and reports remain fixed. It does not evaluate the [prospective timing bounds](ROOFTOP_TRACK.md) or establish that either rule will perform better in the field.

[Decision counts](metrics/projection_recorded.csv) · [Recalculation](../airwatch/projection_recorded.py) · [Checks](../airwatch/test_projection_recorded.py)

The 27 aggregate rows cross the original and retained pair counts with three decisions before and after the restriction. Their order is control, forward and rightward. Q denotes quiet, W a warning and three dashes an unavailable window. For instance, QWW to WWW means the control alone acquired a warning. Each count is a number of repeated simulated windows.

~~~text
python -B -S -m airwatch.projection_recorded
python -B -S -m unittest airwatch.test_projection_recorded
~~~

The public check reconstructs the totals by availability and number of pairs. For an optional private replay use the original project environment with the camera and numerical dependencies available.

~~~text
python -B -m airwatch.projection_recorded --replay Results/report-projection.sqlite Results/pixel-clock.sqlite Results/new_recorded.csv
~~~

The replay checks the original report masks and two-component mean residuals against the archive before applying the restriction. Both sets of decisions also agree with separate scalar sums over the contributing vectors. A separate direct pinhole calculation using the archived camera axes and focal lengths reproduced all 27 rows.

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
