# Does an image warning locate the displacement on the correct side?

This retrospective analysis joins the [encounter decisions](PROJECTION_ENCOUNTER.md) to the [horizontal fits](PROJECTION_VECTOR.md). The marginal counts are known. With a 25 m forward displacement, 498 of 2,971 complete quiet controls acquired a warning. The fitted displacement pointed into the forward half-plane on 2,100 of 3,445 complete encounters. Neither number gives the fraction of new warnings with the correct sign.

## Comparisons fixed before joining the archives

Use the original Guarded tracks, estimated age and threshold of five. Retain the three scheduled windows, original position errors and packet masks. Require identical masks in the control and four 25 m shifts. Of 5,280 replays, report the numbers complete, partial and unobserved before conditioning on the control. Require two or more pairs per window and rank two for the full fit. Check that the fitted displacements use exactly the same reports as the warning decisions.

For each axis compare opposite displacements, forward and rearward or rightward and leftward. For each sign count the complete encounters with a quiet control, those acquiring a warning in any window, and how many such warnings have a positive dot product between the single displaced fit and the injected vector. Evaluate the fit at the end of the encounter, even when the first warning was earlier. Count a zero dot product as unsuccessful. Preserve quiet outcomes and controls that already warned. The primary comparison is forward versus rightward on the same initially quiet encounters. Include the two negative shifts as checks on directional asymmetry.

Also ask whether the fit would recover **both** signs on a given axis. For constant opposite shifts of length 25 m and a common rank-two design, the two fits equal the control fit plus or minus the displacement. Both signs are correct exactly when the absolute control error projected on that axis is below 25 m. At least one sign must be correct. The count with both signs correct is therefore the sum of the two published correct counts less the complete count. Verify these implications directly, using the original control estimates and the injected directions. Stop if mask, rank, constant-shift or numerical agreement checks fail.

## Checks and reporting

Cross-tabulate control warning, positive and negative shift warnings, and the two direction decisions on each axis. Retain all cells, including zeros. Validate the public frequencies against the original marginal tables. Independently reconstruct the sign decisions from the control projection and the warnings from the original three scores. Report how many passages contribute new warnings and the range of the fraction with correct sign after omitting each passage. Publish only aggregate frequencies and sensitivity summaries.

The nine simulated passages repeat report histories across recordings. These comparisons describe that panel. The sign check uses simulation truth for scoring only. It cannot certify the magnitude of the fitted vector, identify a physical cause or establish what a live monitor could infer at the first warning.
