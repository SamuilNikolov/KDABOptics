# Does a warning persist between the tested course angles?

The [nine-angle comparison](PROJECTION_COURSE.md#how-much-rotation-changes-the-warning-set) is already known. At 25 m forward, 59 of 920 original gains persisted at all nine angles. This follow-up asks whether a quiet score can occur between samples. It uses no additional flights.

## Population and decision

Use the original Guarded comparison with the shared age estimate. Hold report positions, time choices, observed anchors, image geometry and unshifted decisions fixed. Start with the 10,346 quiet controls on identical reports. Within these, test persistence separately among the 920 original forward gains and 10,346 original rightward gains. Rotate the imposed shift through a **common** angle over each four-slot window. Evaluate the closed intervals from −1° to +1°, −2° to +2°, −5° to +5° and −10° to +10°.

For each direction and span report the number of original gains that meet the threshold throughout, those with a verified subthreshold example, those that lose image support and those unresolved. Treat the last category as unknown. Compare the counts with the existing sampled results on the same windows. Report any gain that survives all the tested angles in a span yet fails inside it. The threshold includes equality.

## Bounding the score

Use the stored numerical coordinates as fixed inputs. With $t=\tan(\alpha/2)$, replace cosine and sine by $(1-t^2)/(1+t^2)$ and $2t/(1+t^2)$. After multiplying by $1+t^2$, each camera coordinate is quadratic in $t$. For an interval $[l,h]$ and $q(t)=a+bt+ct^2$ use coefficients

$$
q(l),\qquad a+b(l+h)/2+clh,\qquad q(h).
$$

For $t=(1-s)l+sh$, their weights are $(1-s)^2$, $2s(1-s)$ and $s^2$. If the three depth coefficients are positive, each projected point lies in the convex hull of the three coefficient ratios. To see this, multiply each weight by its depth coefficient and divide by their weighted sum. These new weights are nonnegative and sum to one.

Check the rectangular image and lens aperture for each report. Bound each component of the mean residual by the corresponding extrema of the projected coordinates after subtracting the measured anchors. Use the minimum distance from this rectangle to zero for a lower bound on Eq. (4). A rectangle entirely beyond or on the threshold establishes a warning over that interval. Otherwise bisect or exhibit a point with a strictly quiet score. Check support separately. A loose bound is insufficient to declare a loss.

Use rational bounds on the endpoints, with outward rounding for proofs and inward bounds for counterexamples. Retain unresolved cases after a maximum of 24 bisections along a branch or 4,096 interval checks per window and span. Verify the zero-angle decisions, the original grid frequencies and the nested counts. Exercise equality, image boundaries and an interior failure on constructed examples. Publish only aggregate frequencies, calculations and tests.

These are geometric bounds for the given data and a common change in direction. They cannot establish accuracy of a course measurement or cover unrelated errors in position, camera calibration or timing.
