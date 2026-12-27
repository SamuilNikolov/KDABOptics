# Recovering from larger clock jumps

[Results and transfer checks](IMAGE_BROAD.md) · Original plan recorded in commit `817b9c1`.

Freeze this plan before producing panel 898000–898119. The [independent-step study](IMAGE_JUMP.md) had a severe failure beyond its 0.9 s training limit. Test whether extending clock coverage to 1.65 s requires retraining. All models use the same earlier images, motion checks, quality labels and frozen signed distance estimate for a given report pair.

**Primary comparison.** Recalibrate the existing direction network on all twelve earlier scenarios. Compare it to the same architecture refitted on all twelve and calibrated on the same controls. Keep both sets of direction and distance outputs. Use at most eight false histories across 8,064 calibration controls, counting any first alert on any scenario once. No calibration results from the new test seeds are used to select the rules.

Evaluate the paired change in supported **backward estimates within 5 m** on the 0.95–1.65 s step with 5% pulse substitutions, relative to the recalibrated direction output. Use 10,800 histories per direction including misses, ten blocks of 12 timing seeds, and report forward changes and control counts as well. Support requires correct association on both observations, shift and estimate both over 10 m in the expected direction and a quiet matched control. Report the twelve-scenario false-control union.

**Secondary comparisons.** Include the unchanged original direction rule and a conservative camera and velocity margin for a 1.65 s fault. Test transfer beyond the new design with 1.70–2.40 s steps and a return to the previous clock after a brief excursion. Report remaining sensitivity in the usual 0.2–0.9 s range and under clean timing. A timing mismatch is not proof of a particular cause. All runs reuse ten synthetic views.
