# Shared imagery in the lateral and first-warning estimates

**All 46 exposures used in the 96 coincident first-warning fits also appeared among the 73 exposures behind the 188 large unshifted lateral estimates.** Both results came from the same recording and the same 96 simulated report histories. They describe two consequences of a discrepancy in one recording. They provide no independent replication across flights.

[Replay counts](metrics/projection_shared_frames.csv) · [Exposure counts](metrics/projection_shared_frames_uses.csv) · [Public calculation](../airwatch/projection_shared_frames.py) · [Archive comparison](../airwatch/projection_shared_frames_study.py)

## What coincided?

We compared two previously observed concentrations of errors across 5,280 replays of 55 recordings from nine simulated passages. Each replay paired a recording with one of 96 report histories. The comparison used the original Guarded tracks and shared clock. We selected these two outcomes after examining the earlier results.

The [lateral analysis](metrics/projection_display_overlap.csv) counted windows with an absolute lateral estimate of at least 25 m in the absence of an imposed displacement. All 188 occurred among the 756 unshifted warnings in 11,102 usable windows. The [first-warning comparison](PROJECTION_VECTOR_OVERLAP.md) counted replays in which the control ellipse excluded the origin and the projected intervals for separate 25 m forward and rightward shifts lay wholly below zero. Each stream used its own first warning. All three times agreed in these 96 replays.

In 92 replays the lateral estimate reached 25 m in magnitude at both 6 and 10 s. Two more reached that magnitude only at 6 s and two only at 10 s. The first large estimate coincided with the three warnings in all 96 replays. The other 92 large estimates came from later windows in those same replays. No replay had a large estimate at 14 s.

## How much imagery was shared?

The lateral windows used 615 report and image pairs. The first-warning fits used 342 pairs through the cutoff, counting a pair only once across the three streams. Of these, 341 pairs came from the warning windows themselves and appeared in both analyses in the same histories. One earlier isolated observation also entered a fit. Its image appeared in a large lateral window under a different report history.

Counting images regardless of history gives 46 shared exposures and 27 used only in the large lateral windows. The shared exposures accounted for 459 of the 615 lateral pairs. A repeated exposure can be paired with different reports, so these pair counts do not measure the number of independent images. The comparison cannot determine whether reference point, tracking or association accounts for the errors.

## Reproduction

~~~text
python -B -S -m airwatch.projection_shared_frames
python -B -S -m unittest airwatch.test_projection_shared_frames
~~~

In the replay counts, cutoff gives the common first-warning time for the three events above. A dash means the replay did not meet all three criteria. The next three indicators mark large lateral estimates in windows ending at 6, 10 and 14 s. Count gives the number of replays with that pattern.

The exposure counts group images by their frequency of use in large lateral windows, fits through the cutoff, warning windows and pairs matched within the same replay, respectively. Count gives the number of distinct images with those frequencies. Public checks reconcile these counts with both earlier studies.

The original six simulation archives and NumPy are required to repeat the comparison of individual observations. The calculation matches images by recording and exposure slot. It matches pairs within the same report history and checks the original decision times before counting. Only aggregate frequencies leave the calculation.

~~~text
python -B -m unittest airwatch.test_projection_shared_frames_study
python -B -m airwatch.projection_shared_frames_study PATH_TO_ARCHIVES
~~~

A separate calculation using the two normal equations and the specified temporal correlation reconstructed the first warnings, interval classifications and lateral means from stored residuals, bearings and signed distances. It reproduced all four replay frequencies and all 34 exposure frequencies.
