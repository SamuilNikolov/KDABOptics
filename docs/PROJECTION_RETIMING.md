# How many warnings survive a small clock offset?

**A 25 m forward displacement introduced 920 warnings at the original alignment. Of these, 828 remained new throughout a common ±25 ms change to the requested image time.** All 920 retained enough matched reports. At some offsets the unchanged control warned in nine windows. In the other 83 affected windows the displaced score fell below threshold. Only two of the original 920 ever changed the set of reports included in the calculation.

This is a sensitivity analysis on the same nine simulated passages used for the [primary comparison](REPORT_PROJECTION.md). It asks what happens when the same images are available but the system searches for the aircraft at a slightly different time. The 25 ms range comes from the proposed [rooftop camera budget](ROOFTOP_VALIDATION.md). No field clock performance is assumed.

[Plan fixed before replay](PROJECTION_RETIMING_PLAN.md) · [20 aggregate comparisons](metrics/projection_retiming.csv) · [Time association and statistics](../airwatch/projection_retiming.py) · [Archive builder](../airwatch/projection_retiming_study.py)

## Direction and timing

Each row has 15,840 scheduled Guarded windows. The control row counts unshifted warnings. The other rows count warnings that appeared after displacement, with a quiet control and the same reports in both decisions at that offset.

| Change to the report | Request 25 ms earlier | Original alignment | Request 25 ms later | At every offset | At one or more offsets |
|---|---:|---:|---:|---:|---:|
| Unchanged | 752 | 756 | 757 | 735 | 774 |
| 25 m forward | 993 | 920 | 843 | 828 | 1,008 |
| 25 m behind | 759 | 809 | 861 | 739 | 880 |
| 25 m right | 10,354 | 10,346 | 10,348 | 10,320 | 10,378 |
| 25 m left | 10,354 | 10,346 | 10,348 | 10,320 | 10,378 |

Selecting a later image lets the aircraft travel farther before the optical measurement. This tends to reduce the apparent forward difference and enlarge a rearward one. The total forward count ranged from 842 to 993. The smallest total occurred between the endpoints. No single offset produced all 1,008 possible new warnings. Likewise, the 828 that persisted refer to the same windows at every offset, not the lowest total at any one offset.

For the forward case, 90.0% of the original new warnings persisted. They represent 5.23% of all scheduled windows. Giving each underlying passage equal weight yields 6.30%, ranging from 4.81% to 7.08% when omitting one passage at a time. These values describe sensitivity to the recorded passages. The repeated images and timing histories do not provide independent flight trials.

With 100 ms of additional hidden target age, the forward count at the original alignment was 698, of which 635 persisted. Rearward counts rose to 982 at the original alignment and 920 throughout the interval. Silhouette retained 712 of 791 forward responses under shared timing and 518 of 578 with hidden age. Timing stability alone does not establish a correct warning. For example, 735 of 756 control warnings also persisted in the main comparison.

The [separate reference-point calculation](PROJECTION_ANCHORS.md) also produced a count of 828. There it is the total after replacing measured points with simulated positions, including 34 windows absent from the original 920. Here it is a subset of the original 920 with the measured points retained. The identical totals have different meanings.

The [nearest-exposure comparison](PROJECTION_FRAME_TIE.md) changes the tie convention while keeping the requested times fixed. It separates exact ties from loss of a match at the timing boundary.

## Why thirteen checks suffice

The [planned calculation](PROJECTION_RETIMING_PLAN.md#sampling-the-entire-interval) uses an integer timebase of 240 ticks/s. Receipts occur at integer seconds, fitted corrections are multiples of six ticks and exposures have indices separated by multiples of eight ticks. Nearest-exposure ties occur at even ticks. The 50 ms tolerance adds or subtracts twelve ticks. The entire requested interval spans six ticks on either side of zero. Checking every even tick, including the endpoints, covers all possible boundaries. Every odd tick samples the interior between neighboring boundaries. The selected frame cannot change elsewhere. The original implementation and the integer search agreed for every checked selection.

This argument applies to the recorded time grid. A common shift of the requested image time leaves the original track, delivery times, report loss and calibration fixed. Real camera timing, frame availability and individual report age can vary independently. This test supplies no distribution of such errors or probability of an actual navigation fault.

## Reproduction and interpretation

The first command checks hand-scored cases and the published CSV against the primary table. The second requires the two original private archives and fresh output names. Set a future UTC deadline.

```powershell
python -B -m unittest airwatch.test_projection_retiming
python -B -m airwatch.projection_retiming_study Results/report-projection.sqlite Results/pixel-clock.sqlite Results/retiming.sqlite Results/projection_retiming.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

All zero-offset frame selections, reasons, packet masks and residuals reproduced the original two timing conditions. A separate reconstruction from the chosen frames and projected coordinates checked the 4,118,400 scheduled score entries, including unsupported comparisons. The private archive retains the exact frame indices, reasons, masks, residuals, settings and source hashes.

In the table, `events_+1` denotes a shift of 1/240 s toward a later image. `supported_all` requires support at each offset. The contributing reports may change with the offset. Among original events we first count any loss of matched support, then a newly warning control, then any quiet shifted score. `changed_membership` overlaps those categories. `stable_same_membership` requires the event and the original packet set throughout. Percentages use all scheduled windows, with equal weighting across passages for the omission range.
