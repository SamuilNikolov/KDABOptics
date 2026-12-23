# Planning the next validation

This is a development checklist. No prospective results are reported here. The protocol and implementation must be frozen together before any reserved stations or new noise draws are used.

## Primary question

Given one optical track already associated with a report stream, what discrepancy can be detected, how soon and with what error? Preserve the distinction between the image-derived measurement and its association with a reported identifier. An unexplained discrepancy cannot by itself diagnose a receiver fault, interference, bad metadata, poor calibration or malicious intent. Missing fixes and silence are separate observations.

| Test | Needed before a new evaluation |
|---|---|
| Sustained position shift | Freeze both the threshold policy and decision clock after comparing short-memory recovery against long false-response exposure. Keep along-ray controls. |
| Slow displacement | Preserve constant offsets, timing-only effects and changes in timing as nuisance controls. Evaluate signed growth and delay separately from first threshold crossing. |
| Height and depth | State the horizontal or span error allowance. Include invalid assumptions and persistent errors. Preserve uncertainty and no-estimate counts. |
| Velocity and attitude | Keep optical rates separate from position differences and reported velocity. Identify exactly which body axes, course and climb are measured. Withhold unsupported quantities. |
| Timing | Compare spatial explanations before reporting a clock sign. Include uninformative intervals and shifts beyond the search limit. |
| Association | Measure how long since the last unique association and whether the two votes relied entirely on retained links. Include interrupted tracks. |
| Transport and visibility | Separate packet time, required future imagery and decision time. Preserve missing and delayed endpoints. Treat repeated weather renderings and appearance variants as correlated. |

## Evidence boundaries

1. **Existing image development.** Use unchanged recording identifiers and packet times. Check the original decision before adding diagnostics. Report paired opportunities, valid estimates, unsupported first alerts and unknown correspondence. Later successful matches cannot rescue the first alert.
2. **Analytical confirmation.** Use fresh station and measurement seeds only after recording the exact policy, event generator, measurement code, reference scorer, denominators and failure criteria. Include the seed allocation and all nuisance groups in the frozen plan. Run each declared arm on paired observations, preserving failures in the denominator. New draws on a shared circuit still share flight geometry.
3. **Unseen dynamics.** Reserve at least one trajectory family or motion distribution outside the repeated synthetic circuits. Evaluate acceleration and changing viewing geometry independently of visibility. A complete optical track is an assumption in analytical measurements.
4. **Field validation.** Requires synchronized local camera and decoded feed recordings, a surveyed or independently calibrated camera pose, a height datum check and reference correspondence independent of the compared report. Synthetic outcomes cannot establish these facts.

Archive the configurations, full denominators, direction-dependent sensitivity, initial and steady errors, timing of decisions and matched controls. Counts on overlapping windows and repeated measurements should never be presented as independent flights. Any change informed by prospective results requires a fresh confirmation set.
