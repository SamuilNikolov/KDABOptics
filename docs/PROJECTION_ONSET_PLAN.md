# Protocol for step and ramp timing in a single camera

The [constant-shift experiment](REPORT_PROJECTION.md) measured individual windows. Here we ask when a warning first appears after a change, how many histories were already warning, and how many could not be checked. These are exploratory analyses on previously studied recordings. The following contrasts are specified before the transient replay.

## Design

1. Preserve all opening camera selections, exposure matches, random packet schedules, lenses, profiles and four alignment settings from the projection study. Keep the two [published thresholds](PROJECTION_THRESHOLDS.md) unchanged. The primary condition is Guarded with shared timing and the fixed threshold. Only the simulated reported position changes.
2. Use a hypothetical onset at simulation time 6 s. The first four nominal receipts at 3–6 s describe earlier positions. Receipts at 7–14 s describe post-onset positions. Use actual simulated measurement times including the unobserved timing jitter to generate the injection. Keep the receipt times as decision times. The inference rule never receives the onset, time of measurement, target label, shift direction or size.
3. Compare a step and a six-second linear ramp that reaches and holds the same final offset. Use ±25 and ±60 m along the instantaneous horizontal course and to its right. Include a zero-offset control for the entire history. Use the same exposure and report errors across all treatments within each clock setting.
4. Calculate the same two-dimensional residual-vector mean over the four latest scheduled reports, requiring at least two valid pairs. Start at the fourth scheduled report. Test each subsequent second only if the newest pair is valid. A dropped or invisible update cannot trigger a new alert solely by aging out another sample.

## Counting and time

The baseline check is the first four-report window, whether or not its last report was received. Separate unavailable and already warning histories from supported quiet histories. Only the latter qualify for a new alert. Preserve all histories in the primary denominator. Of the quiet histories distinguish no subsequent supported update, supported follow-up without an alert by 8 s, and a first alert at 1 through 8 s. Keep the last supported follow-up time separately. An interrupted or empty observation sequence does not establish an absence of discrepancy.

Report both the first warning and a stricter paired endpoint. Count a first warning as incremental if its unshifted counterpart has not warned through that decision and has the identical four-report inclusion mask at that decision. Never move a first alert to a later time to gain credit. Separately count earlier or coincident nominal warnings and changed packet masks. Report first-alert timing only for histories that actually warned. Include cumulative incidence by second over all scheduled histories and equal-passage weighting, and keep the injected magnitude at the triggering measurement separate from the final offset.

Each profile and clock has 55 × 96 = 5,280 histories per arm. These reuse nine passages of five simulated aircraft seeds. Group alternative views and skies by passage. Full paired decisions, exclusion reasons and source links stay local. The clock experiment models report age and loss. It does not include physical camera delivery or compute latency. A warning cannot establish the cause of the mismatch.
