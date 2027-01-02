# Does the directional result depend on calibrating delay with separate stereo observations?

The [target comparison](REPORT_PROJECTION.md) uses one image stream, with a delay estimate derived from simulated stereo observations of other aircraft. The original totals are known. With estimated age, a fixed 500 ms correction and no correction, respectively, 920, 943 and 199 forward warnings were new. The common population and agreement of these warning sets need a joint calculation.

## Paired reanalysis

Keep the 55 Guarded recordings, nine development passages, 96 histories and three scheduled windows per recording and history. Use the same images, previously selected optical tracks, simulated target positions, timing jitter, losses, errors and fixed score threshold of five. Compare the three archived choices of exposure time on these 15,840 windows.

1. Use the delay estimate from other aircraft, excluding the target.
2. Subtract the simulator's 500 ms nominal age. This uses a known setting and leaves individual timing jitter unresolved.
3. Use receipt time without correcting for age.

For each timing rule verify the same contributing reports for the unshifted, 25 m forward and 25 m rightward cases. Check all availability and warning totals against the [previously published table](metrics/report_projection.csv). Keep unavailable outcomes separate. Quantify losses of common support due to unavailability and due to different report membership.

The primary comparison retains only windows with at least two identical contributing reports under all three rules and quiet controls throughout. Compare the number of new rightward and forward warnings within each rule. For forward shifts, report agreement and both directions of change relative to the estimated delay. Compare the control counts before requiring quiet controls. Report the sign of the directional difference by passage, retaining the nine original passages as the units. No claim of independent replication or field clock accuracy follows from this analysis.

Publish a joint frequency table and aggregated passage checks without individual identifiers. Verify the matched counts from the public frequencies and cross-check them by independently enumerating the archived masks and warning decisions.
