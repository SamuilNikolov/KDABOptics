# Allow a different timing error on each of four reports

The [common-offset analysis](PROJECTION_RETIMING.md) used the same change to the requested image time for all four reports in a window. An error in the reported measurement epoch can instead vary from update to update. Before evaluating that case, specify a second, deliberately conservative analysis.

## Primary comparison

Use the original 55 recordings with both profiles, shared correction and extra hidden age, and all 15,840 scheduled windows per condition. Apply a separate bounded error of up to ±25 ms to each request. Preserve the observed track and reported values. Use the same offset for the same report in the unshifted and displaced calculations. Evaluate the original controls and the four 25 m signed changes at the fixed threshold. The main question is how many of the 828 forward Guarded responses robust to a common offset still qualify under independent choices of offset on each report. Here independent choices mean no constraint linking the errors. This is a set of possibilities, without a probability model.

## Evaluation

Use the original timing grid and all distinct exposure choices from the [13-point calculation](PROJECTION_RETIMING_PLAN.md). Include the missing value when any offset permits it. The set of possible choices for a four-report window is the Cartesian product of the four sets. Recompute the signed mean residual for every combination using the actual selected anchors. Preserve the fixed report masks, optical failures and aperture checks within each choice. The report membership can change between choices. Do not mix frames from different choices when comparing a displacement with its control.

* First recover every common-offset result as a special case. Require the varying-offset intersection to be contained in the common-offset intersection and the varying-offset union to contain the common-offset union. Verify the four-slot enumeration on hand-scored cases and against direct enumeration on a bounded subset of the original schedules.
* Report zero-offset, common-offset and varying-offset counts. Count the number of cases in which all choices qualify and the number in which any choice qualifies. Partition losses among previously persistent events into loss of support, a warning on the unchanged control and a quiet displaced decision in that order. Give the corresponding unshifted results. Include the number of additional windows affected by varying the offset within each window.
* Use all scheduled windows and equal passage weights. Report omission ranges by passage. Preserve per-window counts and outcomes privately with source hashes and frozen settings. Do not treat different frame combinations as independent observations. Avoid replicating the full Cartesian product on disk.

This perturbation does not model an additional physical delay or change the trajectory underlying a report. It tests sensitivity to the choice of comparison image. A late report and a misdated report can have different consequences. Do not combine this analysis with field evidence, alter the deployed threshold or treat persistence as proof of a fault.
