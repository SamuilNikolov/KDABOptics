# Exact-image control for the camera placement study

This is an analytical companion to the [frozen flight panel](VIEW_PANEL_PLAN.md). It can run without any rendered images or detector. It assumes an exact image of the aircraft origin at every required time. It cannot determine whether a detector will acquire that aircraft, identify it or retain the track. It cannot alter the prospective comparison or its inputs.

## Fixed comparisons

Use the ten flight motions and two single-camera poses specified by the panel. Match all 96 packet histories within each flight across the views and the five report arms. Preserve 15% random loss even for the ideal cases. Keep the same threshold, report masks, averaging rule, direction signs and primary endpoint. Compute the warning transitions with [the same paired counting code](../airwatch/view_panel_stats.py). Distinguish the following five conditions before running the calculations.

| Condition | Report coordinates | Image point |
|---|---|---|
| Geometry | Exact, plus the test displacement | Exact at the true measurement epoch |
| Known epoch | Correlated position noise and test displacement | Exact at the true measurement epoch |
| Nominal | Same as known epoch | Exact at receipt minus 0.5 s |
| Hidden 100 ms | As nominal with 0.1 s more delay | Exact at receipt minus 0.5 s |
| Receipt | Same as nominal | Exact at receipt |

The first two conditions require an unavailable ideal clock and continuous subframe interpolation. The last three use 30 Hz frame times and assume no detection loss or localization error. Jitter is applied to measurement time in every case. The nominal comparison is primary. Compare +25 m forward, keep −25 m and both right-axis signs as secondary checks, and retain unshifted warnings separately. Also check if hidden delay changes the direction of the forward and rearward responses. Do not select a threshold or camera using these outcomes.

## Verification and interpretation

Reconstruct the synthetic geometry in relative coordinates, with no field recordings or private assets. Independently compare all resulting decisions with the frozen camera and packet definitions using the installed calibrated lens implementation. Check masks, signed residuals and warnings. Publish aggregate counts and sensitivity to omitting a flight or a whole aircraft type.

Differences between conditions are conditional on these chosen motions. Noise can increase the apparent response when an ideal displacement lies just below the threshold. Neither a new alert nor its absence in this calculation measures real detector performance. Once camera recordings exist, repeat the comparison with observed support at ideal image positions and with the measured anchors. Until then both optical comparisons are pending.
