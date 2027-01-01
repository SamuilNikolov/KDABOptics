# Which lateral displacement does additional report age oppose?

**KD-629.** The [analytical site comparison](VIEW_GEOMETRY.md) showed different counts for the two lateral signs under added age. This follow-up uses the existing ten paths. It is an exploratory check of the projection model. The earlier totals were available when the comparison was specified.

## Direction from geometry alone

Let the horizontal unit vector **b** point from the camera to the aircraft and let **u** be the horizontal unit course. Define **r** = (**u** north component, minus **u** east component) in east and north coordinates. The camera lies to the aircraft's right if the dot product of **r** and the vector from aircraft to camera is positive.

Orient the bearing toward the course by reversing **b** on approach. Write α for the clockwise angle from this oriented bearing to **u**. The [bearing calculation](VIEW_BEARING.md) gives the signed horizontal contribution of a forward offset and a rightward offset as dF sin α + dR cos α. For small extra age τ, the forward component is approximately −vτ at horizontal speed v. On the specified paths cos α is positive. Thus the delay contribution opposes a rightward displacement when sin α is positive and a leftward one when sin α is negative. Changing between approach and recession reverses the relation between the physical side of the camera and this sign.

Use the midpoint of each path to assign the sign at each site before inspecting responses. Verify it at every scored report using the actual difference between simulated positions 100 ms apart projected onto the bearing normal. Check the orientation of both instantaneous courses. Withhold an ambiguous or changing sign. The approximation supplies a direction only. Retain the original three-dimensional projection, elevation, turns, errors, losses and threshold for scoring. A change in one component need not change the norm of the mean residual or the warning.

## Paired check

The [geometry check](../airwatch/view_aspect.py) assigns the midpoint label and tests the actual finite difference at all 12 scheduled positions in each of 96 histories, including reports that will subsequently be dropped. On the ten specified paths, the sign was unchanged across the two sites and throughout each path. Both signs occur in each direction of flight. The [tests](../airwatch/test_view_aspect.py) also use known northbound examples and reject ambiguous geometry. Run `python -B -m unittest airwatch.test_view_aspect` to repeat these checks. No warning outcome is used to classify a path.

1. Use nominal and 100 ms older reports under the same 500 ms correction. Retain unshifted controls and both separate 25 m lateral offsets. Use the same contributing reports and quiet controls in both views and times. Reconcile the exclusions with [the earlier timing comparison](VIEW_DIRECTION.md). Count the supporting paths and windows. Keep the 2,880 scheduled opportunities visible throughout.
2. Compare opposite lateral shifts within each path. For each site and sign relative to the delay contribution, report warnings, new gains and losses on adding age, including persistent and absent responses. Also retain the original right and left signs. Reconcile the two classifications and the earlier counts within each timing condition.
3. Give the change in warning fraction for the opposed offset less the change for the other offset. Include the pooled difference, the mean of path differences and the range omitting each whole path. Check approach and recession separately. Keep undefined comparisons empty and retain zero cells. Do not equate packet draws with flights.
4. The geometry is fixed by path. Speed, turn rate, height history and viewing angle can vary together. The paired sign comparison does not isolate a causal effect of site. No optical acquisition, track selection, receiver or physical navigation fault is tested.
