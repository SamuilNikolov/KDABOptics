# Which direction did the fit indicate at the first warning?

**The ordering reversed between the first warning and the end of the encounter.** On the same 498 simulated encounters the fitted component had the correct sign at the first warning in 402 forward and 286 rightward trials. At 14 s those counts were 368 and 459. The two first warnings could occur at different times. A rightward displacement always produced a warning at 6 s, whereas 380 of the 498 forward warnings first appeared later.

[Comparison plan](PROJECTION_VECTOR_FIRST_PLAN.md) · [Joint frequencies](metrics/projection_vector_first.csv) · [Passage totals](metrics/projection_vector_first_groups.csv) · [Public calculation](../airwatch/projection_vector_first.py) · [Archive calculation](../airwatch/projection_vector_first_study.py)

## What entered each estimate

We retained the [Guarded track](REPORT_PROJECTION.md) selected from the first two seconds of imagery alone. We held the shared age estimate from separate turns of other aircraft fixed. The scheduled 1 Hz receipts at 3 through 14 s formed three disjoint windows ending at 6, 10 and 14 s. Each required at least two valid pairs. The decision used the original threshold of five. We imposed a constant 25 m shift from the first report onward. The [step and ramp experiment](PROJECTION_ONSET.md) uses a separate time origin and moving windows.

We fitted one [horizontal displacement](PROJECTION_VECTOR.md) to all available pairs through each cutoff. The estimator used only the observed bearings and signed distances from the displaced stream. Each exposure lay between track selection and its own scheduled receipt. The sign was correct if the dot product of the fitted displacement with the imposed shift was strictly positive. All fits on the 2,971 complete quiet controls and their displaced copies had rank two. A correct sign leaves the magnitude uncertain.

Of 5,280 replays, 1,441 had no usable window, 394 had one or two and 3,445 had three. Of those complete encounters, 474 warned without displacement. All 2,971 remaining encounters warned after the rightward shift. Only 498 also warned after the forward shift. The paired comparison below uses these 498. The secondary rightward comparison also includes the 2,473 without a forward warning.

## Changes between first and final estimates

The First and Final columns give the number correct at the indicated time. The last four columns partition each sample according to when the sign was correct.

| Trial | Sample | First | Final | Both | First only | Final only | Neither |
|---|---:|---:|---:|---:|---:|---:|---:|
| Forward | 498 | 402 | 368 | 340 | 62 | 28 | 68 |
| Rightward | 498 | 286 | 459 | 262 | 24 | 197 | 15 |
| All rightward | 2,971 | 1,887 | 2,809 | 1,773 | 114 | 1,036 | 48 |

At each shift's first warning the rightward fraction minus the forward fraction was −23.29 percentage points. Omitting one passage at a time gave −27.00 to −18.16 points. At 14 s the difference was +18.27 points, with an omission range of +16.25 to +19.95. These ranges describe sensitivity to the nine simulated passages. Each shared motion with detector development and each supplied repeated report histories.

## How much of the difference depends on the cutoff?

Here the last four columns partition the same 498 encounters according to which shift gave a correct sign. Each trial used one displaced stream. Only the row for each shift's own first warning allows two different cutoffs within an encounter.

| Cutoff | Forward | Rightward | Both | Forward only | Rightward only | Neither |
|---|---:|---:|---:|---:|---:|---:|
| At 6 s | 298 | 286 | 104 | 194 | 182 | 18 |
| At each first warning | 402 | 286 | 207 | 195 | 79 | 17 |
| At the first forward warning | 402 | 365 | 270 | 132 | 95 | 1 |
| At 14 s | 368 | 459 | 330 | 38 | 129 | 1 |

Evaluating both estimates at 6 s reduced the apparent forward advantage from 116 to 12 correct signs. This calculation includes forward trials that had yet to warn. Using the first forward warning for both fits gave a difference of 37. The latter cutoff depends on the forward copy and would be unknown to an observer of the rightward stream.

## When did the forward warning first occur?

| Window end | Encounters | First correct | Final correct | First only | Final only |
|---|---:|---:|---:|---:|---:|
| 6 s | 118 | 56 | 43 | 35 | 22 |
| 10 s | 143 | 131 | 110 | 27 | 6 |
| 14 s | 237 | 215 | 215 | 0 | 0 |

For 237 forward trials the first warning and the final fit used the same observations. In the other 261, 62 changed from correct to incorrect and 28 from incorrect to correct. The first-warning comparison combines different amounts of data with selection on the warning itself. It cannot establish that the camera resolves forward errors more readily. Each fit uses observations only through the specified cutoff. Complete coverage, the quiet control and the two warnings are retrospective inclusion criteria. This calculation excludes delivery and processing delay. It provides no evidence of a particular cause.

## Reproduction

The first two fields of the joint table give the index of the first warned window for each shift (zero if none). The next two fields give the sign at each of the three cumulative cutoffs. C denotes a correct sign, I an incorrect or zero projection and U an unavailable estimate. Each row counts all encounters sharing those outcomes. The second file contains one set of totals per passage without identifiers. The public calculation reconciles the final estimates with the [previously published joint counts](PROJECTION_VECTOR_SIGN.md), then repeats the difference after each passage omission.

    python -B -S -m airwatch.projection_vector_first
    python -B -S -m unittest airwatch.test_projection_vector_first

With NumPy and the four existing archives in a single directory, the following commands refit the two displaced streams, check masks and exposure times and compare the aggregate results. The checks include agreement with the control fit translated by the injected vector, within one micrometer per component. An independent calculation using the two-row determinants of the control bearing equations and the recorded course reproduced all 93 joint frequencies and nine passage totals.

    python -B -m airwatch.projection_vector_first_study PATH_TO_ARCHIVES
    python -B -m unittest airwatch.test_projection_vector_first_study

The read-only inputs are the version 1 report projection, encounter, vector and bearing databases. To save only aggregate results, add `--write` with a new directory.
