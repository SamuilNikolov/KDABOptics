# Sensitivity of the timing comparison to the simulated reports

**In all 64 repeats, increasing report age by 100 ms suppressed fewer warnings for a 25 m forward displacement when the camera requested images at the exact position epochs.** The difference in net changes averaged 2.25 percentage points of the matched windows with four quiet controls. The standard deviation across repeats was 0.24 points. The corresponding change in control warnings varied in both directions.

[Analysis plan](PROJECTION_TRUE_TIME_REPEATS_PLAN.md) · [Original comparison](PROJECTION_TRUE_TIME.md) · [Earlier repeats](PROJECTION_REPEATS.md) · [117 summary rows](metrics/projection_true_time_repeats.csv)

## What varied

Each repeat used new position errors, losses and jitter in 96 twelve-report histories per passage. All views of the same passage shared those histories. We retained the 55 optical selections, including abstentions, the nine simulated passages, the correction estimated from other aircraft and the warning threshold. The original histories do not enter the repeat means or standard deviations.

At each age we selected the closest available measured image point to either the estimated or the exact simulated position epoch. The exact epoch included the report's jitter. It supplied a time for matching after optical selection. No report coordinate entered that selection. Increasing age moved the simulated position epoch 100 ms earlier, preserving errors and losses. Under estimated timing the requested time stayed fixed. With exact timing the request moved 100 ms earlier as well.

## Which windows entered the comparison?

Each repeat started with 15,840 scheduled windows. The following counts are means per repeat. The first pair of columns uses each condition's own support. The third column counts unshifted warnings after requiring identical contributing reports under all four conditions. The last column also excludes any window that warned in any of the four unshifted controls.

| Timing rule and age | Usable | Control warnings | Matched control warnings | Forward warnings on four quiet controls |
|---|---:|---:|---:|---:|
| Estimated, nominal | 11,164.86 | 712.03 | 629.42 | 967.59 |
| Estimated, extra 100 ms | 11,164.86 | 715.06 | 632.42 | 729.98 |
| Exact, nominal | 11,160.23 | 703.81 | 623.31 | 966.92 |
| Exact, extra 100 ms | 11,173.44 | 700.84 | 618.67 | 956.48 |

The common report set averaged 10,765.58 windows per repeat. Of these, 10,086.34 had four quiet controls on average, with 9,968 to 10,223 across repeats. Each displaced comparison retained the same contributing reports on this subset. The restriction selects windows using all four controls. A receiver observing a single real flight could not make this selection.

## Paired change in forward warnings

Within a repeat let the change for each timing rule be the count at increased age minus the count at nominal age, using the same quiet windows. Subtract the change with estimated timing from the change with exact timing. Divide by the number of quiet windows in that repeat and multiply by 100. A positive value means that the forward warning rate fell less or rose more with exact timing. The primary estimate averages these paired differences across repeats.

| Measure | Original | Mean | Sample SD | Minimum | Maximum |
|---|---:|---:|---:|---:|---:|
| Change with estimated timing, warnings | −241 | −237.61 | 24.47 | −296 | −191 |
| Change with exact timing, warnings | −9 | −10.44 | 6.65 | −21 | 8 |
| Difference in changes, warnings | 232 | 227.17 | 24.58 | 176 | 285 |
| Per 100 common quiet windows | 2.32 | 2.25 | 0.24 | 1.76 | 2.81 |
| Same contrast, equal passage weights | 4.02 | 3.99 | 0.45 | 3.24 | 4.88 |
| Per 100 scheduled windows | 1.46 | 1.43 | 0.16 | 1.11 | 1.80 |

With estimated timing, added age removed forward warnings and introduced none on this subset. With exact epochs it removed 20.61 and introduced 10.17 on average. The net change with exact epochs was negative in 59 repeats and positive in five. The estimated losses split into four groups under exact timing. On average 161.34 warned at both ages, 63.31 at neither, 9.44 still lost a warning and 3.52 gained one. Counts are rounded separately.

For 25 m rightward, every retained window warned in all four conditions. This leaves no room for an increase on those windows. For the unshifted comparison on all matched reports, the difference in changes was negative in 42 repeats, zero in seven and positive in 15. The paired change in forward response cannot establish a consistent reduction in false alarms.

The Monte Carlo standard error of the primary mean was 0.030 percentage points, the sample standard deviation divided by eight. This describes the precision of the repeat mean under the simulation assumptions. Giving each passage equal weight changes the estimate considerably because the numbers of qualifying windows differ. These repeats add no flight paths or independent optical observations.

## Verification

~~~powershell
python -B -S -m airwatch.projection_true_time_repeats
python -B -S -m unittest airwatch.test_projection_true_time_repeats
python -B -m unittest airwatch.test_projection_true_time_repeats_study
python -B -m airwatch.projection_true_time_repeats_study ARCHIVE_DIRECTORY
~~~

The [public check](../airwatch/projection_true_time_repeats.py) verifies the original cells, earlier repeat summaries, mean identities, sign counts and consistency of rounded moments. The generated examples test missing observations, changing membership, all sixteen transitions and the difference between averaging rates and pooling counts. Public summaries cannot reconstruct the individual repeats.

The [complete replay](../airwatch/projection_true_time_repeats_study.py) needs the private v1 pixel-clock, vectors, report-projection and projection-repeats archives and the optical replay environment. It checks hashes and seeds, then processes one recording at a time. Estimated-time decisions and contributing reports must reproduce the archived arrays. A second calculation enumerates candidate frames, projects the same positions by direct perspective division and sums image residuals for exact timing. It checks all 6,177,600 exact-time decisions or abstentions across 65 panels, two ages and three conditions. The replay counts the joint cells by two encodings and checks the rates and sample moments separately. It writes no files by default.

In the CSV the first state in each joint cell denotes estimated timing and the second denotes exact timing. The suffixes `shared` and `late100` denote nominal and increased age. The `event` counts use each rule's own support. For controls these are warnings. For displacements they require the corresponding control to be quiet. The `matched` rows use the common reports for controls and further require four quiet controls for displacements. The `lower`, `tied` and `higher` columns count negative, zero and positive values across the 64 repeats.
