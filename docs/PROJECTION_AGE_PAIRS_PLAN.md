# Is the effect of hidden age stable under image timing uncertainty?

The [per-report analysis](PROJECTION_JITTER.md) counted 826 persistent new forward warnings at the original report age and 633 with 100 ms of extra hidden age. The counts alone cannot distinguish warnings lost from warnings gained. The following paired analysis is defined after observing those marginal counts and before examining transitions between histories.

## Pairing

Use the original nine simulated passages, 55 rendered views, 96 report histories per view, both frozen trackers and the unchanged control plus the four signed 25 m changes. Pair histories by recording, timing draw and window. Verify the same track observations, represented-time estimates, loss masks and exposure choices across the two report ages. The original packet generator uses the same position noise and jitter with the trajectory sampled 100 ms earlier. Preserve the original course-relative displacement at each represented epoch.

At each exposure choice require usable reports with the same packet mask across all four comparisons (control and displaced at each age). For controls only, require the same usable reports at both ages. Check this requirement across every per-report choice within ±25 ms, with the same exposure assigned to a report in all conditions. Report the size and exclusions of this restricted set out of 15,840 scheduled windows. Keep the denominator fixed across all choices. Do not equate loss of support with a zero change.

## Contrast

The primary outcome is the new warning indicator at the older age minus its counterpart at the original age, for 25 m forward with Guarded. Evaluate additional directions, controls and Silhouette separately. Tabulate paired gains, losses and the net change at zero image timing offset on the restricted set. Count gains and losses that apply under every choice for their window. Also count those possible under at least one choice. Allow overlap between possible gains and losses when a window can go either way.

Compute the smallest and largest paired net change over the restricted set when offsets can vary by report and window. For each window minimize and maximize the signed change over joint selections before summing. The two endpoints describe a conservative range for this finite panel under unconstrained timing errors. They are not confidence limits or probabilities. Also compute the extrema when one offset applies across the entire panel. Check that the common-offset range is contained in the varying-offset range and contains the zero offset result.

Express limits in counts and as percentage points of the restricted sample. Repeat after averaging rates equally over represented passages and omitting one passage at a time. Disclose how many passages contribute, keep the full scheduled total alongside each result and leave undefined endpoints blank. Preserve per-window counts privately and reproduce the earlier marginal and common-offset decisions as checks. Do not infer the physical cause of any inconsistency.
