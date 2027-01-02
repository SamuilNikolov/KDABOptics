# Can missing observations erase the difference between viewpoints?

The [camera comparison](VIEW_GEOMETRY.md) requires an image point at each requested time. The [localization bounds](VIEW_LOCALIZATION.md) move the point without changing the observation schedule. A missing measurement can also change the average over the reports that remain. The direction of that change depends on which observations are lost.

This exploratory sensitivity analysis concerns a 25 m forward displacement on the same ten analytical paths. We have already seen the complete-image results. We fix the following comparison before examining the effect of missing observations. It leaves the [acquisition protocol](VIEW_PANEL_PLAN.md) unchanged.

## Which observations can be absent?

The monitor requests an image 500 ms before each scheduled receipt, at 2.5 through 13.5 s in one-second increments. The 96 simulated report histories for a path all request those same twelve images. The camera, commanded motion and request schedule do not change when the report errors, losses or epochs change.

* Separate the twelve requests into three disjoint blocks of four. For each path, view and block remove **at most one** requested observation. Compare with no removals and with at most two. Enumerate all permitted choices including the complete block. There are 1, 5 and 11 choices at the three allowances. Removing three would leave too few pairs even with no radio loss.
* At a missing request assume that no valid observation exists within the matching tolerance. Retained observations occur at the requested time. A missing request therefore represents a gap in track measurements. It is not necessarily a single missing video frame.
* Use the same missing times for all 96 histories of that block, including both the original and the displaced stream. A lost radio report remains lost. Removing the image at that time does not remove another report. The two sites can have different gaps. The two timing conditions are evaluated separately.
* Retain the specified 1 Hz traffic, packet errors, losses, jitter and camera geometry. Use nominal report age and a further 100 ms of hidden age with the same correction. No selection, retiming or threshold adjustment follows a warning. A gap does not cause a change of aircraft identity or later tracking failure in this model.

## Recompute each comparison

Intersect the included packet mask with the remaining observation times. Use exactly those pairs for both copies of the report stream. Recompute the mean of the signed image residuals before applying the norm. A window with fewer than two pairs is unavailable. It contributes no warning and cannot count as a quiet control. Keep the 2,880 scheduled windows per site in the denominator.

At zero image error, count usable windows, unshifted warnings and new warnings for each choice of missing times. A new warning requires a quiet control below five and a displaced score at or above five. Repeat with the [one-unit bound](VIEW_LOCALIZATION_PLAN.md) on the mean image error. Within a window, one translation must satisfy both conditions. No error distribution is assumed.

## Bound the site difference

For each block on each path, **sum over the 96 histories before choosing the extremes**. For example, suppose removing the first observation eliminates a gain from one history and removing the second eliminates a gain from another. If no single omission eliminates both, the block must retain at least one of these gains. Choosing the worst omission for each history would incorrectly allow both to disappear.

For each measure, take the smallest lower count and largest upper count over permitted masks. Sum these limits over blocks and paths. Subtract the near-axis upper count of new warnings from the oblique lower count for the lower limit of the contrast. Reverse the choice of endpoints for the upper limit. Report both in percentage points of scheduled windows. Also give the number of paths with a strictly positive lower limit and the ranges after omitting each complete path or aircraft type.

These are extremes over specified observation patterns. The calculation does not estimate a probability of missing a measurement. At zero image error the separate site extrema for a given measure are attainable because blocks use disjoint images and sites can differ. Bounds for different measures need not be attained together. With bounded image error, separate extrema across histories may require incompatible translations of a shared image. Report these as outer limits. A nonpositive lower limit alone cannot establish a reversal.

## Verification and release

1. Reproduce the no-gap cells of the [localization table](metrics/view_localization.csv) at radii zero and one, including the 37 unavailable windows. Verify packet masks and support across views, timing conditions and displacement arms before removing observations.
2. Check all permitted four-bit masks against direct selection of individual residuals. Compare the shared-error decisions against the independent angular calculation. Confirm that allowing more gaps cannot narrow any range.
3. At zero radius, retain a mask attaining each extremum internally and check the count by rescoring the selected reports. Test the two-history counterexample above and cases where losing an observation creates a warning, clears a warning or makes a window unavailable.
4. Publish only aggregate counts by analytical path, timing, site, allowance and image radius, with a standard-library reconstruction of all displayed numbers. Individual observations remain outside the repository.

This analysis cannot establish a detector error rate, bound the effect of incorrect association or replace the [pending camera comparison](VIEW_PANEL_STATUS.md). Its purpose is to specify what assumptions about coverage a comparison of the two views requires.
