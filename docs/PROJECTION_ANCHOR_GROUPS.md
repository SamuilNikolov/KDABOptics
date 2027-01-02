# Why the image point matters more for some recordings

**Five recordings accounted for 194 of the net reduction of 199 unshifted warnings when we substituted the simulated aircraft origin.** The concentration of new forward warnings persisted after substitution. Among controls quiet at both image points, six recordings supplied 57.08% of the new forward warnings at the measured point and 57.68% at the reference point. They supplied 13.89% of the eligible windows.

[Retrospective specification](PROJECTION_ANCHOR_GROUPS_PLAN.md) · [Joint counts](metrics/projection_anchor_groups.csv) · [Calculation](../airwatch/projection_anchor_groups.py) · [Checks](../airwatch/test_projection_anchor_groups.py)

## What is held fixed?

The [recording analysis](PROJECTION_CONCENTRATION.md) ranked the 55 recordings by the number of unshifted warnings and separately by new warnings after a 25 m forward shift. Each selection includes the recordings needed to reach half the respective count, including boundary ties. We kept both selections fixed. The two partitions describe the same 15,840 scheduled windows and must be read separately.

Guarded selected a track from imagery alone. We retained its exposures, the original reports and age estimates, and the threshold of five. We then replaced each contributing image point with the projection of the intended aircraft origin at that exposure. This [diagnostic](PROJECTION_ANCHORS.md) requires simulator truth. All 4,738 unavailable windows remain unavailable.

## Unshifted controls

| Ranked by unshifted warnings | Usable | Measured | Cleared | Added | Reference |
|---|---:|---:|---:|---:|---:|
| Five selected recordings | 1,317 | 391 | 199 | 5 | 197 |
| Other 50 | 9,785 | 365 | 34 | 29 | 360 |
| All | 11,102 | 756 | 233 | 34 | 557 |

In the five recordings the warning rate fell from 29.69% to 14.96%. Elsewhere it fell from 3.73% to 3.68%. The 194 net decrease in the five recordings comprises 199 warnings cleared and five introduced. Across the entire panel, 233 cleared and 34 were introduced.

One recording contained all 190 windows with an anchor separated from the simulated origin by at least the larger of 8 pixels and half a box width. Of these windows, 189 warned at the measured point and none at the reference point. This recording belonged to the five selected by control warnings. The distance check followed track selection and cannot establish the identity of the selected object.

## Forward displacement

A new warning requires a quiet control. Substitution can change both that control and the shifted decision. First we required **both controls to be quiet** to isolate the change in the shifted decision.

| Ranked by new forward warnings | Quiet at both points | Measured | Lost | Gained | Reference |
|---|---:|---:|---:|---:|---:|
| Six selected recordings | 1,432 | 516 | 55 | 1 | 462 |
| Other 49 | 8,880 | 388 | 55 | 6 | 339 |
| All | 10,312 | 904 | 110 | 7 | 801 |

The six recordings contributed 462 of 801 new warnings at the reference point. Their warning rate was 32.26% compared with 3.82% elsewhere. None of the 190 windows containing a distant anchor belonged to this set.

Allowing each point its own quiet controls restores 16 measured and 27 reference warnings. The 794 warnings common to both methods remain unchanged. The overall change is therefore

$$
(801+27)-(904+16) = (7-110)+(27-16) = -92.
$$

This recovers the [original comparison](metrics/projection_anchors.csv) of 920 with 828. The 16 and 27 count warnings on windows eligible under only one control rule. They are subsets of the 34 and 233 windows with differing control decisions.

## Limits

Selection by the original counts favors recordings with many measured warnings. The reference comparison uses the same trajectories, reports and exposures. Even an exact projected point leaves variation in geometry, report error and timing. These comparisons do not separate those effects, establish an association error or predict performance on new flights. That requires independently selected tracks and new imagery.

## Verification

The [public table](metrics/projection_anchor_groups.csv) gives counts of the 16 possible combinations of the unshifted and forward decisions at the measured and reference points. One denotes a warning. The flagged column counts windows in the same cell with a distant anchor. The two partitions must yield identical joint totals. The checks also reconstruct the original control and forward margins, including the split by anchor distance.

~~~text
python -B -S -m airwatch.projection_anchor_groups
python -B -S -m unittest airwatch.test_projection_anchor_groups
~~~

The [archive reduction](../airwatch/projection_anchor_groups_study.py) additionally needs the project's optics dependencies and two private replay archives. It verifies report membership, reconstructs the reference residual on the original exposures, checks the rightward response and matches both recording histograms. A separate scalar calculation checked all 47,520 scheduled decisions across the three conditions. It reproduced every usable decision and all 44 aggregate counts checked across the four groups.

~~~text
python -B -m airwatch.projection_anchor_groups_study Results/report-projection-v1.sqlite Results/projection-anchors-v1.sqlite Results/new-counts.csv
~~~
