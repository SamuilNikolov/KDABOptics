# Does the starting alignment of the two clocks matter?

This analysis follows the [fixed-frame study](PROJECTION_FRAME_SUPPORT.md). The published nominal schedule lost 36 of 920 new forward warnings over ±1 ms. The [13 offsets](PROJECTION_RETIMING.md) and their totals are also known. Before examining the joint changes at other starting alignments, fix the following comparison.

## Clock model

Shift the requested exposure times together by an initial offset from −1/60 s through +1/60 s. This spans one nominal frame period. Around each starting offset, vary the common request time by a further ±1 ms. Keep the 55 Guarded recordings, original reports under shared timing, frozen track observations and all missing frames. Do not wrap either endpoint or assume that the results are periodic. This changes time association after acquisition. It cannot simulate the images from another shutter phase.

Nominal exposures are spaced by multiples of 1/30 s and the original requests lie on a 25 ms grid. Exposure ties and the 50 ms tolerance boundary can therefore occur only at multiples of 1/120 s relative to the original request. A ±1 ms perturbation can touch one of these boundaries only within 1 ms of it. Over one frame period there are three interior boundaries and two endpoints. Their neighborhoods cover at most 8 ms out of 1000/30 ms, or **24% of the starting interval**. This is a geometric upper bound on the fraction of starting offsets at which a decision could change. It gives no probability for a real clock or for an individual warning.

The [exact partition](../airwatch/projection_frame_phase.py) divides the starting interval at each boundary and at a distance of 1 ms on either side. Each open cell has the same nominal time region and the same set of regions reached by the perturbation. Use its midpoint. Retain the 13 singleton cuts separately for exact extrema and the original alignment. The 12 open intervals alone contribute to length-weighted averages. All samples lie within the existing ±25 ms replay. Test the mapping with `python -B -S -m unittest airwatch.test_projection_frame_phase`. A separate enumeration checks the region intersections at 4,001 starting offsets including both sides of every cut.

## Planned comparison

For each starting offset, take the warnings present at that offset as the baseline. Count new warnings for 25 m forward that fail to persist across its ±1 ms neighborhood. Keep the same offset for both streams. Partition losses into missing matched support, a control warning and loss of the shifted warning, in that order. Repeat for unshifted warnings, 25 m rearward and both lateral directions. Retain 15,840 scheduled windows per comparison. Use the same rule as the earlier study for new warnings.

Average the count lost over the starting interval by length, and report it per scheduled window. Report the corresponding initial and persistent counts, the original zero-offset result, and the range including singletons. Give equal-passage and single-omission results for the mean lost fraction. Reconcile all zero-offset results with the [existing frame totals](metrics/projection_frame_support.csv) and nominal values with the [original time sweep](metrics/projection_retiming.csv). Publish aggregate counts only. Avoid interpreting average sensitivity as performance on independent flights.
