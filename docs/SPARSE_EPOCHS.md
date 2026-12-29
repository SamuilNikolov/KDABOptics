# Can two independent position times help at 1 Hz?

**On the same 848 histories with exactly two good timestamps, requiring both to agree raised detections of a sustained 25 m shift from 97 to 427 behind and from 164 to 553 ahead.** One corrupt reading made averaging risky. Two clocks repeating the same stale epoch remained a much larger problem.

[Paired comparisons](metrics/sparse_epochs.csv) · [Clock rules](../airwatch/sparse_epochs.py) · [Experiment](../airwatch/sparse_study.py) · [Parent receipt study](RECEIPT_CLOCK.md)

## Keep arrival time, packet loss and camera outputs fixed

Reuse the 15 KDAB recordings of five passages in three skies, one stereo pair in flight, a 50 ms wait at receipt and the 4 m optical correction. Each recording has 256 repeated radio and clock draws. Of 3,840 histories, 2,832 have at least three usable observations in each five-packet window. All rules use this common set. Estimates use the late window only.

The table adds 500 ms of unreported age to every late position. Each independent position timestamp has up to 50 ms error and is randomly missing 40% of the time. For each sign, shift every late report by the same distance. A call requires the entire estimated displacement interval to be at least 20 m in that direction. A new call excludes an unshifted control that already triggered in that direction. Columns with two counts give behind then ahead.

| Rule | Unresolved at zero | Calls at ±15 m | New calls at ±25 m | Mean interval width |
|---|---:|---:|---:|---:|
| Reserve extra age on each missing tag | 628 | 4 / 64 | 942 / 1,220 | 20.62 m |
| Prefer three tags | 622 | 7 / 111 | 1,103 / 1,396 | 19.28 m |
| Use the mean with two | 378 | 9 / 162 | 1,581 / 1,938 | 13.02 m |
| Require agreement with two | 399 | 9 / 133 | 1,433 / 1,785 | 14.17 m |
| Accept even one | 93 | 16 / 215 | 1,833 / 2,278 | 7.02 m |
| Allow for one bad tag | 1,025 | 2 / 42 | 868 / 1,094 | 26.99 m |

No method crossed the threshold on an unshifted control in this particular sparse test. The 15 m results show why that alone is insufficient. Favoring more available evidence can still push a genuine subthreshold offset across the boundary.

## Challenge the timestamps

* Move the first available independent position epoch 500 ms earlier than recorded in the sparse test. Averaging with two produced 57 false forward calls and allowing one produced 222. Requiring agreement with two gave zero here. Moving that epoch 500 ms later gave four, 112 and zero false backward calls respectively.
* Let auxiliary timestamps share the incorrect primary epoch while retaining separate noise and missingness. Agreement with two gave **389 false backward calls**, compared with 287 for the three-tag preference. Agreement does not prove independent timing.
* Supply tags only at the first two late opportunities, subject to normal loss and optical availability. Agreement gave 1,084 / 1,377 new detections versus 112 / 165 for the three-tag preference. These offsets persist for the **entire** window. Early evidence cannot tell us if an offset began or ended after the last tag.

## Reproduce and analyze

The [onset and recovery study](TRANSITION_CLOCK.md) tests how long estimates remain misleading after a shift begins or ends.

For every missing tag the reserve spans an extra 0–1 s on that packet. Take medians of the lower and upper bounds separately. The preference rules instead take medians over only tagged reports once enough are present. For exactly two tags, agreement takes the smaller lower and larger upper endpoint. For three or more it uses the tagged median. The one-bad-tag rule widens the three-tag result to include every single deletion. Below three tags it substitutes the full age reserve for each suspect reading in turn.

The other age profiles are nominal, 1 s hidden throughout, 500 ms starting at the third late position and a 1 s pulse on positions two and three. The report includes paired gains and losses against the three-tag preference for each pattern, failure mode and tag count. The all row overlaps the subsets. The two original sparse controls are checked against the parent for every eligible history to within 0.0000001 m.

```powershell
python -B -m airwatch.sparse_study Results/receipt.sqlite Results/sparse.sqlite
python -B -m airwatch.sparse_epoch_report Results/sparse.sqlite Results/sparse_epochs.csv
python -B -m unittest airwatch.test_sparse_epochs
```

The private version 1 database retains 576,000 rows including 151,200 missing estimates. Join the local `results` view by recording and draw across methods, and by variant and draw to the parent packet records. Preserve the seed and passage groups for resampling. Bounds are metres. Missing bounds retain an eligibility reason. Keep all row data and provenance sidecars local. These repeated synthetic trials do not establish field performance or identify the cause of a discrepancy.
