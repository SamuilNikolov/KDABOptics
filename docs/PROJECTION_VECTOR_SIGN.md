# Does the fitted displacement point in the right direction after a warning?

**Of 498 new encounter warnings for a 25 m forward displacement, the final horizontal fit pointed forward in 368.** In the other 130 it failed the direction test. The 25 m rightward shift introduced 2,971 encounter warnings. Of these, 2,809 had a rightward component. These two fractions condition on different warning sets. The fit uses the whole encounter, including evidence that may arrive after the first warning.

[Comparison plan](PROJECTION_VECTOR_SIGN_PLAN.md) · [Joint counts](metrics/projection_vector_sign.csv) · [Passage frequencies](metrics/projection_vector_sign_groups.csv) · [Public calculation](../airwatch/projection_vector_sign.py) · [Archive comparison](../airwatch/projection_vector_sign_study.py)

## What was measured

We paired the [fixed-threshold warnings](PROJECTION_ENCOUNTER.md) with the [least-squares fit](PROJECTION_VECTOR.md) on the same reports. Each replay combined one Guarded recording with one simulated 1 Hz history using the age estimate from other aircraft. Of 5,280 replays, 1,441 had no usable window, 394 had one or two and 3,445 had all three. Every complete fit had rank two. The unshifted control warned in 474 complete encounters. The remaining 2,971 had no warning and retained identical report membership under all four shifts.

An encounter acquired a warning if any of its three windows warned after displacement and none warned before. We fitted one horizontal vector to the displaced stream alone. For scoring, a positive dot product of this estimate with the injected vector indicated the correct half-plane. A zero component counted as unsuccessful. Neither the injected vector nor the paired control entered the fit. A positive dot product does not establish a correct magnitude.

| Shift of 25 m | New warnings | Correct sign | Fraction of new warnings | Passages contributing | Range on omitting one passage |
|---|---:|---:|---:|---:|---:|
| Forward | 498 | 368 | 73.90% | 9 | 72.12–75.48% |
| Rearward | 433 | 288 | 66.51% | 8 | 63.61–68.83% |
| Rightward | 2,971 | 2,809 | 94.55% | 9 | 93.62–95.94% |
| Leftward | 2,971 | 2,842 | 95.66% | 9 | 94.84–96.62% |

Using the same 2,971 quiet controls as the denominator, 12.39% both warned and gave the correct forward sign. For the rightward shift the corresponding fraction was 94.55%. The first fraction includes 2,473 encounters without a new forward warning in its denominator. The omission ranges describe sensitivity to the nine development passages. They are not confidence intervals.

## The same warned encounters

After comparing the two warning sets, we restricted the analysis to cases in which **both** separate shifts produced a new encounter warning. All 498 forward warnings qualified, because every rightward trial with a quiet control warned. Each encounter therefore supplied two estimates based on separate copies of the reports.

The estimated sign was correct for both shifts in 330 encounters, for the rightward shift alone in 129, for the forward shift alone in 38 and for neither in one. This gives 459 of 498 (92.17%) for the rightward shift and 368 of 498 (73.90%) for the forward shift. The paired difference is 91 of 498, or 18.27 percentage points. This restricted comparison says nothing about direction in the 2,473 initially quiet encounters without a forward warning.

The [paired counts](metrics/projection_vector_sign_paired.csv) retain all 2,971 quiet controls, including those without a forward warning. We checked all eight cells by refitting the unshifted distances and projecting the result onto the original simulated course and its rightward normal. The pairing is retrospective and conditions on the decisions under study.

## Would the estimate recover the opposite sign?

Let $u$ be a unit vector along the true course or to its right. Let $e$ denote the unshifted fit projected on $u$ in meters. On the fixed rank-two design the projections after opposite 25 m shifts are $e+25$ and $e-25$. Both signs are correct if and only if $-25 < e < 25$. At least one sign must be correct. The number correct for both signs therefore equals the sum of the two correct counts less the total number of complete fits.

* **Along the course**, 2,100 + 1,998 − 3,445 gives 653 of 3,445 complete encounters (18.96%) with both signs correct.
* **Across the course**, 3,259 + 3,291 − 3,445 gives 3,105 of 3,445 (90.13%).

Of the 498 encounters that acquired a forward warning, just 107 would give the correct sign under both forward and rearward shifts. A large forward error already present in the control can give the correct sign for a forward shift and the wrong sign for its reversal. This comparison uses counterfactual copies of the same simulated reports. It does not provide an independent measurement of the control error in a live stream.

## Verification

The [public calculation](../airwatch/projection_vector_sign.py) reads three tables. Each row of the first gives an axis, three binary warning indicators (control, positive shift, negative shift), two binary direction decisions and a count. Positive means forward or rightward. Every combination is retained, including zeros. The second table groups passages by their counts of quiet controls, new warnings and correct signs among those warnings. The third pairs the two positive shifts. The calculation checks all marginal warning transitions and direction counts against the published encounter and vector tables.

    python -B -S -m airwatch.projection_vector_sign
    python -B -S -m unittest airwatch.test_projection_vector_sign

With the private archives and NumPy, provide a new output directory. The archive comparison checks source identity and report masks, retests the three residual magnitudes, and checks both signs directly and from the unshifted fit. An independent calculation using only the archived control bearings, distances, course vectors and original image residuals reproduced all 64 joint cells and 36 grouped counts.

    python -B -m airwatch.projection_vector_sign_study Results/report-projection.sqlite Results/encounters.sqlite Results/vector.sqlite Results/sign-check
    python -B -m unittest airwatch.test_projection_vector_sign_study
