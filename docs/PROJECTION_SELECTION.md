# Holding one optical track through a recording

**The rightward shift introduced at least 9,426 more warnings than the forward shift for every fixed choice among the tied tracks.** Choosing a track for every recording increased the usable count from 11,102 to 14,592 on shared exposures. Even the choice with the fewest unshifted warnings raised the rate from 6.81% to 8.07% of usable windows. These are retrospective bounds on the nine simulated passages.

[Plan](PROJECTION_SELECTION_PLAN.md) · [16 summary rows](metrics/projection_selection.csv) · [Paired calculation](../airwatch/projection_selection.py) · [Replay](../airwatch/projection_selection_study.py) · [Tests](../airwatch/test_projection_selection.py)

## What is allowed to change?

The [original comparison](REPORT_PROJECTION.md) selected an aircraft track in 40 recordings and abstained on 15 ties. Twelve ties had two leading tracks and three had three. Choosing one leader in each gives $2^{12}3^3=110{,}592$ assignments. A choice applies to every simulated report history and displacement for that recording. The target reports never enter optical selection.

We used the [common exposure comparison](PROJECTION_SET.md) for all 15 ties. Each contributing report required the same nearest exposure on every leader. This retained 3,490 of the 4,320 scheduled windows on those recordings. The remaining 830, and 418 unavailable on the original 40 recordings, have no decision. The usable fraction of all 15,840 scheduled windows rose from 70.09% to 92.12%. The [motion rule](PROJECTION_TIE_MOTION.md) on its own exposures supported a further 282 windows. Its results in this table use only common exposures.

We kept the Guarded observations, shared age estimates, threshold of five and signed 25 m shifts. A displaced event requires a new warning on a previously quiet control using identical reports. Both choices below keep one track across the control and all displacements within a window. The final column allows the track to change between windows, even across repeated uses of the same imagery. This relaxation is a check on the effect of holding the choice fixed.

| Count | Original, abstain on ties | Motion, shared exposures | One choice per recording | One choice per window |
|---|---:|---:|---:|---:|
| Unshifted warnings | 756 | 1,691 | 1,177 to 4,244 | 1,172 to 4,246 |
| New forward | 920 | 1,447 | 922 to 1,658 | 920 to 1,680 |
| New behind | 809 | 1,227 | 809 to 1,383 | 809 to 1,383 |
| New right | 10,346 | 12,901 | 10,348 to 13,415 | 10,346 to 13,420 |
| New left | 10,346 | 12,901 | 10,348 to 13,415 | 10,346 to 13,420 |
| Right minus forward | 9,426 | 11,454 | 9,426 to 11,757 | 9,426 to 11,760 |
| Left minus behind | 9,537 | 11,674 | 9,539 to 12,032 | 9,537 to 12,053 |
| Forward minus behind | 111 | 220 | 104 to 284 | −346 to 758 |

For each contrast we subtracted the two new-warning indicators on the same candidate before optimizing. For example, take the rightward and forward counts for each candidate, subtract the second from the first and minimize that difference separately in each recording. The sum of those minima is attainable because each recording permits its own choice. Subtracting the largest forward count from the smallest rightward count would give 8,690. No fixed assignment achieved that value.

The sign of the forward-minus-behind contrast depended on whether the choice could change within a recording. The recording constraint also increased the minimum number of additional unshifted warnings from 416 to 421. The first 416 were unanimous warnings. Avoiding every other warning would require changing tracks.

## Passage sensitivity and scope

With one choice per recording, the rightward excess ranged from 59.51 to 74.22 percentage points of scheduled windows. Equal passage weights gave 51.41 to 69.39 points. Omitting each passage in turn gave equal-weight lower bounds of 45.60 to 56.82 points and upper bounds of 65.83 to 74.42 points. Every passage retained a positive contrast at its minimum. For forward minus behind, only six passages had a strictly positive minimum.

The unshifted warning rate ranged from 8.07% to 29.08% of the 14,592 usable windows. This range describes selections among the recorded candidates on the common exposures. The extrema for different rows need not occur together. An observer cannot select the best assignment from the outcomes in advance. Even agreement across all assignments would not establish that the intended aircraft appeared among the leaders. The primary analysis continues to withhold decisions on ties.

## Reproduction and verification

The [candidate-specific exposure comparison](PROJECTION_SELECTION_SUPPORT.md) allows observations available only on the chosen track and evaluates each control rate with its own usable count.

~~~powershell
python -B -m unittest airwatch.test_projection_selection
python -B -m airwatch.projection_selection_study Results/projection-set.sqlite Results/projection-selection.sqlite Results/projection_selection.csv --until YYYY-MM-DDTHH:MM:SS+00:00
~~~

The second command requires the matching private candidate archive, fresh output paths and a future UTC deadline. The local archive retains the exposure and report masks, candidate events, contribution counts, minimizing and maximizing choices, and provenance. Missing windows have zero contribution to scheduled counts and remain marked unavailable in the mask. All tied extrema use the first candidate in the stored order as a representative choice.

An independent enumeration visited every recording assignment for each endpoint. A second check reselected common exposures from the image measurements and reprojected the simulated reports. It recovered 105,120 candidate decisions and 168,192 contributions including contrasts and missing outcomes. The selected candidates attained each stated extremum. All 436 numerical summary entries agreed with the independent calculations.

In the public table, `original` counts the primary decisions or contrasts, and `motion` adds the motion choice on common exposures. Each bound gives the addition to the original and the combined total. The pooled and equal columns use all scheduled windows. The omission columns give their ranges on dropping one passage. Positive counts describe passages under each extremum. Only control rows also give rates per usable window.
