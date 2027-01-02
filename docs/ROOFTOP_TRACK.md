# Which exposure did the optical track supply?

The proposed rooftop pilot compares a recorded stream with a copy displaced 25 m forward. Equal report counts can conceal a change of exposure. This check reconstructs the recording index for every included update in both conditions. All examples below are constructed.

[Field protocol](ROOFTOP_VALIDATION.md) · [Paired counts](ROOFTOP_PAIRED.md) · [Index check](../airwatch/rooftop_track.py) · [Tests](../airwatch/test_rooftop_track.py)

~~~text
python -B -S -m airwatch.rooftop_paired docs/examples/synthetic_rooftop_v2.json docs/examples/synthetic_timing_sources.json docs/examples/synthetic_rooftop_track.json
python -B -S -m unittest airwatch.test_rooftop_track airwatch.test_rooftop_paired
~~~

Version 3 adds a [score check](ROOFTOP_SCORE.md). It retains all the index checks below and recomputes both scores from the supplied image coordinates. Version 2 still accepts externally supplied scores.

## Freeze the observations before examining coordinates

Use the [version 2 manifest](ROOFTOP_EPOCH.md) and [timestamp register](ROOFTOP_SOURCES.md). For each entry retain the complete sequence of detections on the chosen track, independently of the radio positions and any imposed displacement. Select the track with a strict lead and at least 15 appearances in the first two seconds. A tie or failure to select a track leaves the sequence empty. A reviewer must check the selection against the other tracks. The chosen track alone cannot establish that it led or that it followed the intended aircraft.

In the [version 2 outcomes](examples/synthetic_rooftop_track.json), each optical entry adds `track_frames`, the strictly increasing, zero-based indices of all selected observations in the recording's `exposures_us` array. Use the 15 s interval from entry up to but excluding its end. At 2 s a frame can enter a comparison but cannot help select the track. Use an empty list if no indexed exposure record exists. If clock calibration fails, keep the optical observations and withhold the comparisons.

Each control and forward result adds four `frames` entries. Give the original recording index for a set bit of the [report mask](ROOFTOP_PAIRED.md#inputs-and-ordering) and null for a clear bit. For example, mask 3 and `[65,75,null,null]` retain the first two updates of the second window. The same update in both conditions must use the same frame. Even matching substitutions in both conditions fail the check. Scores remain externally supplied.

## Reconstruct the choice

1. Apply the source, calibration, frozen protocol, prefix and independent association checks. Keep three scheduled windows for every optical entry regardless of whether a comparison is possible.
2. Select the last distinct update in each receipt interval once for both conditions. Apply the [bounded pairing rule](ROOFTOP_EPOCH.md) first to all recorded exposures and again to those with selected observations. Each search starts at 2 s and ends at nominal first receipt. Use the nearest exposure to the midpoint of the position interval, preferring the earlier exposure on a tie. Test the chosen pair against the timing limits. Do not search for a different frame after that test fails.
3. Require the slot to pass in both inventories. A missing detection may change which frame is nearest. Use the track's choice when both pass. A frame too close to receipt can fail the recording check even when an earlier tracked frame would pass. Retain the count of such track-only pairs separately.
4. Check the declared frames against the resulting assignments. Determine which matched windows retain all contributing frame indices under the [sufficient nearest-frame test](ROOFTOP_EPOCH.md#does-the-nearest-exposure-stay-the-same). Check the score itself separately over the [admissible times](ROOFTOP_INTERVAL.md), including changes of membership. A stable subset of frame indices cannot certify the warning.

## Read the rehearsal

| Quantity | Constructed count |
|---|---:|
| Recorded pairs after entry checks | 12 |
| Available only in the recording | 3 |
| Available only on the selected track | 0 |
| Bounded in both inventories | 9 |
| Windows with at least two such pairs | 3 |
| Windows scored on identical reports | 2 |
| Matched windows with all contributing track indices stable | 2 |

The recording supports four pairs in each window. The track supplies three, two and four. The third window uses different report subsets, so it contributes to neither gains nor losses. Removing the observation at index 65 reduces the second window to one pair and leaves two windows with timing support. All three remain scheduled.

In a separate tie test two detections lie 20 ms on either side of the first epoch midpoint. Both satisfy the tolerance. The earlier frame is used, but its selection can change. One of the two matched windows then retains a certificate for every contributing index. Another test moves a replacement exposure from 34,999 to 35,000 microseconds after the requested midpoint. With a 5,001 microsecond camera allowance and 10,000 microseconds of position uncertainty, the maximum separation increases from 50,000 to 50,001 microseconds. The latter fails.

The output groups counts by split and omits the private indices. `recorded_windows` in `track_support` uses the entry checks above. The separate manifest inventory can include unlinked entries. `changed_frame_pairs` counts bounded slots where the nearest tracked observation differs from the nearest recorded frame. `stable_matched_windows` concerns only the declared contributing exposures. The check cannot authenticate the recorded data, verify the imposed shift or estimate field performance. Keep the underlying files private.
