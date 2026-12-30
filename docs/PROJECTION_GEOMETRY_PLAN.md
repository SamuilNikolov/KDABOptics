# Retrospective geometry stratification

The displacement experiment showed different responses to forward and rightward offsets. How much does that distinction depend on the component visible to camera A? This descriptive analysis uses known simulated geometry **only after** the detections, tracks, exposure matching, packet masks and alerts are frozen. It does not provide truth to the detector or estimate an aircraft's range from pixels.

## Reference coordinates

Keep both original profiles, the shared clock, all 55 recordings, each of the 96 schedules and each disjoint four-report window. Use the fixed five-unit threshold. The primary comparisons are ±25 m forward and across track. Include ±60 m and ±100 m as visibility stresses.

* Sample simulation truth at 4, 8 and 12 s, the midpoints of the three nominal measurement windows at 500 ms age. Define horizontal course from the instantaneous velocity at the midpoint. For each tested axis calculate the acute angle between that axis and the line from camera to target. A zero angle denotes a radial shift and 90 degrees a transverse shift. Use the full 3D line of sight.
* For the original and displaced reference points compute the ideal calibrated pinhole coordinates. Label the displacement by the norm of the ideal point difference multiplied by 1,000 and divided by focal length. Record the displacement in pixels and both in-image flags. Use the mathematical pinhole projection outside the crop as a geometric descriptor only. At nonpositive optical depth stop and investigate. Do not assign zero displacement to missing points.
* The mid-window estimate deliberately ignores packet noise, jitter, optical errors, anchor bias and changes of direction within a window. A single projected reference point does not give the score of a mean residual vector. Preserve the actual window support and warnings as measured.

## Summaries

Stratify each axis, sign and level separately. Use the following marginal partitions, inclusive at the lower end. Keep empty bins and show support and passage counts. Do not pool marginal tables with one another.

| Partition | Interior boundaries or categories |
|---|---|
| Ideal displacement in scaled units | 2.5, 5, 10, 20 |
| Acute angle in degrees | 5, 15, 30, 60 |
| Slant range in metres | 1,000, 2,000, 3,000 |
| Local scale in pixels per metre perpendicular to the optical axis | 5, 10, 15 |
| Horizontal field in degrees | 5, 6, 7, 8, 9 |
| Acquisition | Original 29 recordings, additional 26 |
| Weather recipe | Five named recipes from the rendered grid |

Count scheduled and usable windows, nominal warnings and shifted warnings, common report masks, newly triggered and cleared warnings on those masks, comparisons lost or gained, and supported comparisons with changed masks. Flag bins containing fewer than three underlying passages and show the number contributing a common mask. Check each partition against the fixed-threshold totals. Report both the new-warning yield per scheduled window and response among originally quiet windows with the same included reports.

The acquisition cohorts contain different camera and weather mixtures. The camera configuration, aircraft, range and weather contrasts are observational within this panel. These tables do not estimate causal effects of focal length or range, and the many repeated observations cannot supply independent precision. Do not optimize the threshold or bins against these results.
