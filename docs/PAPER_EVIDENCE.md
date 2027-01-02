# When does a rooftop camera reveal a displaced ADS-B report?

[Manuscript](../paper/manuscript.pdf) · [LaTeX package](../paper/PLANS-LaTeX.zip) · [Checks](#verify-the-public-evidence) · [Figures](#manuscript-figures-and-supplementary-plots) · [Limits](#evidence-and-limits)

The 55 simulated recordings show nine [development passages](TRAINING_PHASE.md). We chose the optical track before consulting reported positions. Reusing the 96 report histories for each passage across its recordings gave 5,280 replays. Three disjoint four-report windows per replay gave 15,840 scheduled comparisons. Repeated histories quantify variation in the reports on these flights.

## How to read Table I

The [protocol](PROJECTION_PLAN.md) specified warnings per scheduled window before this replay. In [Table I](../paper/manuscript.pdf#page=6), the fixed threshold and shared age correction gave the following results for Guarded.

* **Scheduled windows.** The [counts](metrics/report_projection.csv) were unshifted 756/15,840 (4.8%), ahead 1,625/15,840 (10.3%), behind 1,512/15,840 (9.5%), right 11,102/15,840 (70.1%), left 11,074/15,840 (69.9%). Each shift was 25 m relative to the course.
* **Usable windows.** The same reports supported all five comparisons in 11,102 windows. The remaining [4,738](PROJECTION_SUPPORT.md) yielded no decision. The 100% response to the rightward shift in Fig. 1 uses only the 11,102 usable windows.
* **Changes on identical reports.** Among 10,346 quiet controls, the forward shift introduced 920 warnings. It also cleared 51 of the 756 control warnings. Thus 756 + 920 − 51 = 1,625. The rightward shift introduced 10,346 warnings and cleared none. These paired changes require the unshifted copy.

## What the later analyses measure

The [direction analysis](PROJECTION_VECTOR_SCHEDULE.md) counts the first warning once per replay. For a forward shift the fit had the correct sign in 691/1,098 replays that warned, or 691/5,280 scheduled replays. For a rightward shift the corresponding fractions were 2,401/3,839 and 2,401/5,280. The sets that warned differ.

Eight seconds after a common first warning for opposite lateral shifts, the [exploratory follow-up](PROJECTION_VECTOR_FOLLOWUP.md) recovered both signs in 3,208 of 3,657 available updates across 5,280 scheduled replays. In [none of these updates](PROJECTION_VECTOR_SUPPORT.md) did both projected joint intervals exclude zero on the correct sides. [Intervals for a single component](PROJECTION_VECTOR_COMPONENT.md) address a narrower question.

The [ideal observer](PROJECTION_IDEAL.md) knew the trajectory and error model. For 100 ms of added report age versus a rearward shift proportional to speed, its probability of choosing correctly from positions alone averaged 50.56% over 864 twelve-report schedules with equal priors. A discrepancy alone cannot establish spoofing. The [rooftop protocol](ROOFTOP_VALIDATION.md) still requires field observations.

### Optical selection and missing measurements

The [track selection analysis](PROJECTION_SELECTION.md) fixes a candidate across all histories of each ambiguous recording. Among 110,592 assignments, the lowest unshifted rate was 1,177/14,592 on shared exposures. When [each candidate supplied its own exposures](PROJECTION_SELECTION_SUPPORT.md), the lowest fraction was 1,313/15,358. Both exceeded the original 756/11,102. These bounds describe forced choices, with no identity labels available. The primary table keeps the abstentions.

The [acquisition analysis](PROJECTION_ACQUISITION.md) projects exact image points on the planned schedule before imposing the recorded track selection. At sunset this step retained 45.3% of the usable analytical windows and 2.4% of the new 25 m forward warnings. These are diagnostic projections only.

The [extended observation interval](PROJECTION_WAIT.md) left all 15 Guarded ties unresolved. Two additional Silhouette selections added 513 usable windows. Of these, 323 warned without any shift and all 81 additional forward responses came from one recording.

The [optical candidate audit](PROJECTION_PREFIX.md) explains why waiting did not resolve Guarded ties. In all 15 recordings the leaders appeared on identical frames. Each of the 763 common frames contained a disjoint pair of boxes. Reference proximity is a retrospective diagnostic only.

The [motion comparison](PROJECTION_TIE_MOTION.md) selected a track in every tie. The additional 3,772 Guarded windows yielded 533 new forward warnings and 941 control warnings. All 652 control warnings involving a distant anchor came from one passage.

The [comparison of every tied track](PROJECTION_SET.md) used the same reports and exposures on all candidates. Of 3,490 Guarded control windows, 416 warned on every candidate and 3,074 gave different decisions across candidates. These ties remain outside the primary estimates.

The [exposure comparison](PROJECTION_FRAME_TIE.md) found 13,613 exact ties in 37,823 requests with a camera match. These ties used [1,491 distinct pairs](PROJECTION_MIDPOINT.md). Selecting the later exposure reduced new forward warnings from 920 to 893. [Interpolation](PROJECTION_INTERPOLATE.md) with nearest-frame fallback retained 11,102 windows. The [localization diagnostic](PROJECTION_INTERPOLATE_ERROR.md) distinguishes error at the requested time from error at the time the simulated position was sampled.

The [comparison of rendered settings](PROJECTION_SKY.md) pairs each sky with noon. Of 264 new forward warnings at noon, 252 had no usable sunset counterpart. Matching reports and exposure times on quiet controls gave 9 warnings at noon and 17 at sunset. Exposure values also changed.

The [five-setting comparison](PROJECTION_SKY_OVERLAP.md) retains 894 of 3,168 scheduled windows from three passages. The 35 forward warnings on this subset occurred in 16 distinct windows. In the other 878 windows the rightward displacement warned and the forward displacement remained quiet in every setting. [Counts by number of settings](metrics/projection_sky_overlap.csv)

### Report timing and the delayed position alternative

The [anchor comparison](PROJECTION_ANCHORS.md) accounts for the change in warnings on exactly the same observations. The [timing check](PROJECTION_RETIMING.md) follows the same windows across a common ±25 ms change in exposure selection. The [per-report analysis](PROJECTION_JITTER.md) lets the choice vary within each window. The [paired age analysis](PROJECTION_AGE_PAIRS.md) compares the same images at two simulated report ages.

The [report age audit](PROJECTION_CLOCK_AUDIT.md) traces the timing correction from ten separate analytical turns to the nine rendered passages. Its [aggregate errors](metrics/projection_clock_audit.csv) distinguish the request time from the actual simulated epoch. The 480 estimates supplied 864 passage histories and 5,280 recording replays. The timing calculation excludes the target aircraft. Its correction is common to the twelve requests of a history.

[Single-aircraft omissions](PROJECTION_OMIT.md) link the calibration errors to the optical results in Sections IV-G and V-I. The [paired timing calculation](PROJECTION_OMIT.md#does-better-timing-imply-more-warnings) compares nominal age error and actual exposure error on identical reports. All 215 differing forward decisions favored the larger correction, although it increased the mean absolute exposure error in 89 of those windows.

The [timing of contributing pairs](PROJECTION_EPOCH_SUPPORT.md) links 37,823 selected exposures to 37,536 pairs in usable windows. Run `python -B -S -m airwatch.projection_epoch_support` to reconcile the [40 public rows](metrics/projection_epoch_support.csv) with the original warning totals. The comparison labels outcomes after scoring. No simulated epochs entered track selection.

The [exact timestamp replay](PROJECTION_TRUE_TIME.md) uses the nearest measured exposure at the simulated position epoch on the frozen track. The [timing rule comparison](metrics/projection_true_time.csv) holds the reports fixed. The [age comparison](metrics/projection_true_time_age.csv) holds the timing rule fixed. The [joint outcomes](metrics/projection_true_time_joint.csv) supply Table IV. Use `python -B -S -m unittest airwatch.test_projection_true_time_summary airwatch.test_projection_true_time_joint airwatch.test_paper_tables` to check all cells and margins against the published aggregates. Reconstructing the pairing itself requires the original archives.

The [64 repeated timing comparisons](PROJECTION_TRUE_TIME_REPEATS.md) retain the original optical measurements and donor clocks. Run `python -B -S -m unittest airwatch.test_projection_true_time_repeats airwatch.test_paper_tables` to reconcile [117 summary rows](metrics/projection_true_time_repeats.csv) with Table IV, earlier repeat statistics and the two reported tables. The repeats exclude the original histories. The same tests distinguish this sample from the [request interval comparison](PROJECTION_AGE_PAIRS.md) in Section V-I.

The [control selection check](PROJECTION_TIMING_SELECTION.md) reconstructs the omitted windows and bounds total warnings on the original common sample. The [direct replay](metrics/projection_timing_selection.csv) supplies all three forward and rightward contrasts in Sections V-I and VI-C. Run `python -B -S -m unittest airwatch.test_projection_timing_selection airwatch.test_paper_tables` without any archives.

The [comparison of delay and displacement](PROJECTION_AGE_EQUIVALENCE.md) exchanges 100 ms of added age for a rearward displacement proportional to the instantaneous horizontal speed. Only five of 11,102 matched Guarded windows changed their warning decision. The continuous residuals differed.

The [ideal observer analysis](PROJECTION_IDEAL.md) considers one received position sequence with a known trajectory and no independent timing evidence. The probability of distinguishing 100 ms of extra age from a speed-dependent rearward shift was 50.56% over twelve scheduled receipts. The probability against a fixed 7 m shift was 75.31%.

The [timing information analysis](PROJECTION_TIME_INFORMATION.md) gives the ideal observer a separate measurement of report age. It shows how repeated clock errors affect the value of this additional measurement. No device accuracy was measured.

The [encounter timing analysis](PROJECTION_INTERVAL.md) extends the common offset to −125 through +25 ms. Of 498 nominal new forward warnings, 408 persisted. Among the 90 losses, 52 involved a control warning, 37 lost the displaced response with a quiet control and one lost paired support.

The [first-warning comparison](PROJECTION_ONSET_INTERVAL.md) checks the four-second deadline over the same offset interval. Of 268 forward and 3,375 rightward step responses, 197 and 3,318 persisted. Among these persistent events, 28 and 458 changed first receipt. The unchanged stream retained 171 of its 187 four-second warnings. These are counts among repeated histories of nine passages.

### Displacement estimates and uncertainty

The [signed distance analysis](PROJECTION_BEARING.md) provides the metric discrepancy estimates for Section V. Its separate regression tests verify the original window counts and sign errors against the published summaries. Fitting a [constant horizontal vector](PROJECTION_VECTOR.md) across each complete encounter gave a median error of 72.65 m. The [reference calculation](PROJECTION_VECTOR_LIMITS.md) retained a median error of 71.59 m with exact bearings at the true measurement epochs. The single signed distance and the vector estimate have different targets.

The [signed distances on warning windows](PROJECTION_DISPLAY.md) reveal a large error in a single recording. The 90th percentile absolute lateral estimate without displacement was 4.22 m across usable windows and 74.21 m among warnings. On the same 756 warning windows, [substitution of the projected aircraft origin](PROJECTION_DISPLAY_REFERENCE.md) reduced the latter value to 5.08 m. All 188 estimates of at least 25 m came from one recording and fell below 25 m after substitution.

The [report covariance calculation](PROJECTION_DISPLAY_UNCERTAINTY.md) uses the same unshifted reports. With exact bearings at measurement time, 4.60% of the usable estimates fell outside nominal 95% limits. Among the original warning windows the fraction was 10.85%. [Independent replacement of the horizontal errors](PROJECTION_DISPLAY_REDRAW.md) gives an expected 5% on these same windows. The warning and the distance share the same position reports. Across [64 repeats with new warning selections](PROJECTION_DISPLAY_REPEATS.md) the fraction outside averaged 13.02% among warnings and 4.54% among quiet windows.

The [selection comparison](PROJECTION_NORMAL_CONTROL.md) relates each displaced first warning to the first warning on unshifted reports. The [joint frequencies](metrics/projection_normal_control.csv) recover both the earlier gap counts and the signed error distributions. Run `python -B -S -m unittest airwatch.test_projection_normal_control` to check the published tables, including the scheduled changes after each passage omission.

The [two targets for transverse error](PROJECTION_NORMAL_REFERENCE.md) use the same observations and first warnings. The [paired frequencies](metrics/projection_normal_reference.csv) distinguish a change of target from a change of estimator. The [summary](metrics/projection_normal_reference_summary.csv) includes signed distributions for the optical, temporal and report noise contributions. Run `python -B -S -m unittest airwatch.test_projection_normal_reference` to check both tables against the [original frequencies](metrics/projection_normal.csv) and the displayed numbers.

For the [first-warning ellipses](PROJECTION_VECTOR_ELLIPSE.md), Sections IV-E and V-G project the two-component uncertainty ellipse onto the known shift axis after fitting. The [decision counts](metrics/projection_vector_ellipse.csv) retain the first warning in each stream, even for incomplete replays. The [passage totals](metrics/projection_vector_ellipse_groups.csv) establish concentration. The separate [matched analysis](PROJECTION_VECTOR_OVERLAP.md) establishes which events coincide and how many exposures the fits reuse. [Section V-G](../paper/manuscript.pdf#page=7) reports the change in decisions at the original warning times. [Numerical examples](../airwatch/test_projection_vector_overlap_study.py) and [manuscript checks](../airwatch/test_paper_tables.py) distinguish a quiet window from a change of sign.

The [covariance study](PROJECTION_VECTOR_COVARIANCE.md) traces the uncertainty ellipse in Section V to the simulated position error process. The [manuscript checks](../airwatch/test_paper_tables.py) reconcile the fitted displacement errors, ellipse exceedances and omission ranges in the text with the original aggregate rows.

The [direction check](PROJECTION_VECTOR_SIGN.md) pairs each warning decision with the horizontal fit over its complete encounter. A 25 m forward shift produced 498 new encounter warnings, of which 368 had a forward estimate. On the same 3,445 complete encounters, the fit gave the correct sign for both opposing shifts in 653 cases along the course and 3,105 across it. Each fit used only one report stream. The comparison between signs uses simulation truth.

The [signed decomposition](PROJECTION_TERMS.md) verifies the three terms of the unshifted residual in Section IV. The simulated position error alone reached threshold in 507 of the 523 control windows that warned with both measured and reference points.

### Scores, thresholds and repeated histories

The [64 conditional repeats](PROJECTION_REPEATS.md) held recordings and reference clock estimates fixed. The difference in newly triggered warnings between 25 m rightward and forward shifts averaged 59.74 percentage points of scheduled windows. The standard deviation across repeats was 0.36 points. Giving each passage equal weight reduced the mean to 51.40 points. The [paired analysis by passage](PROJECTION_MIX.md) traces most of this change to the fraction of windows that were usable and quiet before displacement.

The [joint control counts](PROJECTION_CONTROL_LIMITS.md) show how often a low overall warning fraction coincided with higher rates on most passages. At the common boundary, only three passages met the 5% limit in 32 of the 57 repeats meeting it overall. The [public check](../airwatch/projection_control_limits.py) verifies the two margins and the signed levels. No tested magnitude met all three criteria at that and every larger tested displacement through 100 m.

The [common threshold calculation](PROJECTION_COMMON_THRESHOLD.md) bounds raw warnings for a single norm threshold with at most 5% unshifted warnings on the same controls. At 25 m the maximum was 10.77% forward and 100% rightward. Coverage fell below two thirds at 100 m rightward regardless of threshold.

The [transfer test](PROJECTION_COMMON_TRANSFER.md) applies the original boundary without recalibration. Of 64 panels with different target reports, 57 met the pooled 5% criterion. None met the criterion on every passage. The [denominator comparison](PROJECTION_COMMON_WEIGHT.md) gave a pooled mean of 4.65% and an arithmetic mean of passage rates of 9.67%.

On [complete encounters](PROJECTION_COMMON_ENCOUNTER.md) at the common boundary the mean rate was 3.09% per window and 8.25% per encounter. Every repeat met the 5% criterion per window on that subset. None met it per encounter. [Calibration on complete encounter maxima](PROJECTION_PEAK.md) gave mean rates of 4.84% among complete encounters and 29.45% among partial ones. [One recording](PROJECTION_PEAK_MIX.md) accounted for a mean of 95.28% of partial warnings under the latter calibration.

The [calibration transfer](PROJECTION_CORRELATION_TRANSFER.md) holds the evaluation reports fixed while changing which temporal error model supplies the training controls. The original 95th percentile norm calibration warned on 577 windows, compared with 1,328 when calibrated on independent errors.

The [correlation replay](PROJECTION_CORRELATION.md) varies the simulated position errors at the original fixed threshold. With the same marginal standard deviations, unshifted warnings ranged from 303 to 1,155 on the same 11,102 usable windows.

The [directional threshold comparison](PROJECTION_AXIS_CUTOFF.md) separates the effect of using the horizontal coordinate from that of changing the calibration. Within 10,183 windows where both controls were quiet, a 25 m forward change triggered 1,872 warnings with the horizontal score and 592 with the norm.

The [height comparison](PROJECTION_HEIGHT.md) isolates the effect of a change in the up coordinate. Table III uses [three calibrated scores](PROJECTION_WEIGHT.md), so its common quiet set is seven windows smaller than in the two-score comparison. The [joint tolerance study](PROJECTION_WEIGHT_MARGIN.md) repeats the comparison over all proposed exposure choices and translations. The [table checks](../airwatch/test_paper_tables.py) verify all six numerical tables against public summaries.

The [encounter analysis](PROJECTION_ENCOUNTER.md) groups the three disjoint blocks of a history. Of 3,445 unchanged Guarded replays with complete evidence, 474 warned at least once. These histories reuse the nine recorded passages. The [comparison by completeness](PROJECTION_COMPLETENESS.md) traces 94 of 128 warnings in partial replays to a single recording.

### Camera placement and timing tolerances

The [alignment study](PROJECTION_ALIGNMENT.md) tests the proposed geometric tolerance together with the exposure interval. It distinguishes persistence of an individual decision from the effect of one shift across a recording.

The [analytical onset comparison](VIEW_ONSET.md) provides the paired times for ten additional paths. The [common image offset calculation](PROJECTION_DIRECTION.md) explains why the number of individually invariant events can be smaller than the number that remain for any one translation.

## Verify the public evidence

Run `python -I -S -B paper/verify.py` from the repository root with Python 3.11 or later to check the six numerical tables, four manuscript figures and LaTeX package. Reconstructing the optical tracks requires private inputs.

For the [three questions in the manuscript](../paper/README.md#three-questions-in-the-paper), run `python -B -S -m airwatch.paper_overview` from the repository root. This [summary](../airwatch/paper_overview.py) reconciles the three-window frequencies against the original warning counts. It reports both denominators for the first sign. For the timing comparison it checks the number of differing decisions against the paired table and the ideal observer probability against both the mean error and the positions-only baseline for every timing correlation in Table V. The full public verification prints these results after the tests pass.

From the repository root, run the [public arithmetic audit](../airwatch/paper_audit.py) with Python 3.11 or later. It needs no installed packages, graphics hardware, network, model weights or raw recordings.

```powershell
python -B -S -m airwatch.paper_audit
```

Add `--json` for the 65 counts, denominators and percentages in machine-readable form. The command checks 4,143 rows across 15 tables and validates the original three plot inputs for response, onset and availability. Only the response plot appears in the current manuscript. An inconsistency returns a nonzero exit status. To repeat the regression checks, run `python -B -S -m unittest airwatch.test_paper_audit airwatch.test_projection_figure airwatch.test_projection_onset_figure airwatch.test_projection_support_figure`.

The [five-scene checks](PROJECTION_SKY_OVERLAP.md) reconcile the marginal counts with the pooled experiment and the number of windows that warned in zero through five scenes. A window that warns in three scenes, for example, contributes at most two warnings to any pair of scenes. The audit applies this bound to the largest totals for each subset size. It also checks the nested denominators, passage counts, directional complement and empty comparisons. Several joint patterns can have the same marginal counts. Recovering the observed pattern requires the original matches.

| Published input | Rows | Checks |
|---|---:|---|
| [Projected reports](metrics/report_projection.csv) | 264 | Treatment grid, scheduled and matched counts, warning gains and losses |
| [Thresholds](metrics/projection_thresholds.csv) | 528 | Equal-passage fractions, omission bounds, model pairing and operational criteria at every signed level |
| [Motion screening](metrics/projection_motion.csv) | 528 | Recording attrition and consistency with unscreened counts |
| [Training and test choices](metrics/projection_refit.csv) | 1,056 | Training deletion totals, frozen fold summaries, coverage and paired changes |
| [Time to alert](metrics/projection_onset.csv) | 272 | Cumulative counts, first-warning medians and mutually exclusive outcomes |
| [Complete encounters](metrics/projection_encounter.csv) | 264 | Reconstruction of scheduled encounters from usable blocks and warnings, with paired changes |
| [Common timing intervals](metrics/projection_interval.csv) | 80 | Nominal window and encounter counts, nested intervals, lost events and scheduled fractions |
| [First response across alignments](metrics/projection_onset_interval.csv) | 80 | Quiet baselines, cumulative responses by four and eight seconds, changes in first receipt and loss partitions |
| [Comparison availability](metrics/projection_support.csv) | 264 | Missing report and window partitions, changes of support and packet inclusion |
| [Geometry](metrics/projection_geometry.csv) | 720 | Marginal totals, angle and range limits, missing comparisons and sparse groups |
| [Detector development](metrics/training_phase.csv) | 3 | Motion overlap and proximity accounting across nine passages |
| [Camera A reproduction](metrics/single_replay.csv) | 2 | Exposures, retained tracks, coordinate and label agreement |
| [Standalone schedule](metrics/single_schedule.csv) | 20 | Support and warning transitions against the primary comparison |
| [Rendered settings](metrics/projection_sky.csv) | 50 | Timed matches, marginal warning counts and agreement with pooled counts |
| [Recurrence](metrics/projection_sky_overlap.csv) | 12 | Matched support, occurrence bounds, eligibility and directional transitions |

For example, the same 5,973 new warnings at 100 m rightward represent 95.0% of windows with identical reports, 53.8% of usable controls or 37.7% of all scheduled windows. The denominator determines which question each fraction answers.

This audit checks arithmetic and consistency across public summaries. It cannot recover track assignments, refit omitted training records or verify sensor data from aggregates. Replaying those operations requires the versioned private inputs listed in each linked study. Matplotlib is optional for generating the figures.

## Manuscript figures and supplementary plots

The [portable package](../paper/PLANS-LaTeX.zip) contains these four vector PDFs in manuscript order.

1. [Fig. 1](../paper/manuscript.pdf#page=4) · `figures/response.pdf` · [Warning fractions and coverage](metrics/projection_thresholds.csv) at each signed displacement.
2. [Fig. 2](../paper/manuscript.pdf#page=5) · `figures/bearing.pdf` · [Bearing geometry](../airwatch/bearing_figure.py) for 100 ms of added age in level flight.
3. [Fig. 3](../paper/manuscript.pdf#page=8) · `figures/sign.pdf` · [First warnings by passage](PROJECTION_VECTOR_SCHEDULE.md#how-much-did-pooling-conceal) with scheduled and conditional denominators.
4. [Fig. 4](../paper/manuscript.pdf#page=10) · `figures/ideal.pdf` · [Camera placement](VIEW_GEOMETRY.md) on ten additional analytical paths with exact image positions.

The [figure checks](../paper/README.md#figure-verification) cover all four. The [time to a first warning](#supplementary-plot-of-onset) and [loss of usable comparisons](#supplementary-plot-of-availability) are separate plots.

## Figure 1

**Image-plane response and comparison coverage by displacement.** The first two panels show the fraction of usable four-report windows that produced a warning for the fixed threshold and the 99th-percentile threshold trained on other aircraft seeds. The third panel shows the fraction of all scheduled windows that were usable. Zero displacement retains simulated measurement noise, report loss and timing uncertainty. Orange squares indicate the cross-track direction, and blue circles indicate the along-track direction. Lines connect tested levels. Each point pools repeated 1 Hz schedules over the same nine simulated passages. The optical profile and the shared timing correction are fixed throughout.

From the repository root, use a fresh destination. Plot generation uses Matplotlib and the checked-in aggregate table. The two tests require only standard Python.

```powershell
python -B -S -m unittest airwatch.test_projection_figure
python -B -m airwatch.projection_figure Results/Projection-Fig1.pdf
python -B -m airwatch.projection_figure Results/Projection-Fig1.png
```

## Figure 2

Section IV-D gives the horizontal projection. Run `python -B -S -m unittest airwatch.test_bearing_figure` to verify the perpendicular projection, lateral sign reversal and marked example. Regenerate with `python -B -m airwatch.bearing_figure Results/Bearing.pdf` using a fresh output path.

## Figure 3

Each row above the rule gives the rightward minus forward difference for one passage. Panel A uses scheduled replays. Panel B conditions on warnings for each direction separately. Run `python -B -S -m unittest airwatch.test_projection_figure` to check the passage order, signs and denominators. Regenerate with `python -B -m airwatch.projection_sign_figure Results/FirstSigns.pdf` using a fresh output path.

## Figure 4

**Analytical response to a change in viewpoint and report age.** Each bar represents 2,880 scheduled four-receipt windows from ten newly specified trajectories. Panel A counts unshifted warnings. Panels B and C count warnings introduced by shifting the same included reports 25 m ahead or behind. The near-axis and oblique views have the same midpoint range. Image positions are exact. No detector contributes to this figure.

The [analytical results](VIEW_GEOMETRY.md) are separate from the audit of 15 tables above. NumPy can reconstruct the 82 rows in the geometry, site comparison and timing change summaries from the specified relative geometry, motion and timing draws. The figure also requires Matplotlib.

The [paper tests](../airwatch/test_paper_tables.py) compare Section V-L with [counts by site](metrics/view_geometry.csv), [paired counts](metrics/view_geometry_contrast.csv), [signed distances](metrics/view_bearing.csv) and [time to first warning](metrics/view_onset.csv). At nominal timing, loss removed the same 37 windows in both views. The 2,843 remaining windows include 97 that warned in at least one control. Requiring both controls to be quiet leaves 2,746. The primary comparison still divides by 2,880. The [planned rendering study](VIEW_PANEL_PLAN.md) may lose additional windows at optical selection or measurement.

The [joint outcomes by direction and site](VIEW_DIRECTION.md) give the overlap between forward gains and rightward losses. Run `python -B -m airwatch.view_direction` to reproduce the 64 cells and four summaries. The comparison across both timing conditions uses 2,692 windows with four quiet controls.

The [lateral timing comparison](VIEW_LATERAL_AGE.md) uses the same 2,692 windows. The [sign](../airwatch/view_aspect.py) is determined by the course relative to the bearing. Each path supplies both lateral shifts. The [counts](metrics/view_lateral_age.csv) report changes by left and right and by the sign relative to the added delay. Run `python -B -m airwatch.view_lateral_age` to repeat the calculation.

[Section IV-I](../paper/manuscript.pdf#page=5) also treats the image point as uncertain. The [bounded calculation](VIEW_LOCALIZATION.md) uses the same translated image point for each control and its shifted copy. Under the one-unit bound, the difference in new forward warnings was at least (1,664 − 486) / 2,880, or 40.90 percentage points. At 100 ms of added age it was at least (1,221 − 390) / 2,880, or 28.85 points. [Section V-L](../paper/manuscript.pdf#page=11) gives both results separately from Fig. 4. The [320 aggregate rows](metrics/view_localization.csv) reproduce these bounds with `python -B -S -m airwatch.view_localization_summary`.

The [missing observation comparison](VIEW_GAPS.md) uses the same gaps across the 96 report histories for each block. With up to one observation missing per four requests and a one-unit image error bound, the lower limits are 1,465 − 544 = 921 and 1,058 − 461 = 597 additional new warnings for nominal and increased report age. Run `python -B -S -m airwatch.view_gaps` to reconstruct both tables from [240 path aggregates](metrics/view_gaps.csv). The [numerical replay](../airwatch/view_gaps_study.py) checks every exact-image endpoint by applying its attaining gap pattern to the two report streams.

The [margin diagnostic](VIEW_AGE_MARGIN.md) underlies Table VI. It compares each nominal score with the length of the residual change under added age. It uses the two previously defined speed groups and does not change the threshold. The [four oblique rows](metrics/view_age_margin.csv) group the same 2,692 windows twice, once per shift. The table tests reconcile gains and losses with the pooled lateral comparison for each sign. Recompute all twelve rows with `python -B -m airwatch.view_age_margin`.

```powershell
python -B -m airwatch.view_geometry
python -B -m airwatch.view_geometry_lag
python -B -m airwatch.view_geometry_figure Results/Ideal-views.pdf
```

## Supplementary plot of onset

**Time to a first incremental warning after a 25 m displacement.** The left panel shows an immediate step. The right panel shows a six-second ramp. Each point includes all scheduled histories in the denominator, even those with no optical lock or an earlier warning. The numerator counts first warnings that precede any unshifted warning with matching packet inclusion at that decision. Filled symbols pool the histories. Open symbols give each of the nine underlying passages equal weight. Both panels use Guarded, shared timing and the fixed threshold. Times end at simulated report receipt.

At four seconds, the rightward step yielded 3,375 incremental warnings in 5,280 histories (63.9%), compared with 268 (5.1%) forward. For a ramp these fell to 1,041 (19.7%) and 56 (1.1%). An unshifted control still warned in 427 of 3,523 initially quiet histories over eight seconds. The paired endpoint depends on observing the simulated control and cannot be computed from a single live stream.

```powershell
python -B -S -m unittest airwatch.test_projection_onset_figure
python -B -m airwatch.projection_onset_figure Results/Projection-Onset.pdf
python -B -m airwatch.projection_onset_figure Results/Projection-Onset.png
```

## Supplementary plot of availability

**What happened to the same 11,102 usable control windows after displacement?** Blue shows previously quiet windows that started warning with the same included reports. Light grey covers all other results with the same reports. Hatching indicates changed report inclusion. Dark grey shows lost comparisons. The other 4,738 scheduled windows lacked usable controls and are excluded from this figure. The original fixed threshold, Guarded and shared timing apply throughout.

A lateral shift from 25 to 100 m rightward reduced the share of usable control windows yielding a new warning with unchanged reports from 93.2% to 53.8%. At 100 m, 3,208 previously usable windows no longer had enough projected points in the image. Every remaining usable window warned, demonstrating why the conditional warning fraction alone is insufficient.

```powershell
python -B -S -m unittest airwatch.test_projection_support_figure
python -B -m airwatch.projection_support_figure Results/Projection-Availability.pdf
python -B -m airwatch.projection_support_figure Results/Projection-Availability.png
```

## Evidence and limits

| Question | Evidence | Constraint on interpretation |
|---|---|---|
| Can a single image stream reveal displacement? | [Projection results](REPORT_PROJECTION.md) and [protocol](PROJECTION_PLAN.md) | Camera A only, one intended subject, fixed geometry, no field calibration. |
| Did camera B affect the comparison? | [Standalone replay](SINGLE_SCHEDULE.md) | All 52,494 frame outputs reproduced with A alone. Pairing omitted 64 available exposures. Restoring them added nine usable Guarded windows. |
| Did track selection require a type decision? | [Optical measurement](OPTICAL_MEASUREMENT.md) | Removing type calls after detection preserved both selections and subsequent measurements in all 55 recordings per profile. This does not verify physical identity. |
| Does successful tracking establish type? | [Separate engineering pilot](NEW_FLIGHT_PILOT.md) | Guarded retained all 420 post-selection observations but called the simulated A320neo a DA42 throughout. This pilot is excluded from independent evaluation. |
| Does the panel test unseen trajectories? | [Motion overlap](TRAINING_PHASE.md) and [local archive inventory](TRAJECTORY_SPLIT.md) | All nine simulated passages repeat development motion. None of the screened trials establishes an independent flight path. |
| Why was forward response low? | [Midpoint geometry](PROJECTION_GEOMETRY.md) | The viewing line lay within 12.39° of the course axis. The forward +25 m shift projected below the cutoff in 160/165 reference windows. No side-on course was tested. |
| Would a different view reveal more forward motion? | [Matched analytical comparison](VIEW_GEOMETRY.md) | With exact image positions, oblique viewing added 71.2 percentage points of forward response. Detection and tracking on these motions remain unmeasured. |
| How quickly does a growing displacement trigger a warning? | [Onset replay](PROJECTION_ONSET.md) and [prespecified endpoints](PROJECTION_ONSET_PLAN.md) | Only 3,523 of 5,280 histories had a supported quiet baseline. Timings exclude processing latency. |
| Why do comparisons disappear? | [Support audit](PROJECTION_SUPPORT.md) | Tied prefixes accounted for 91.2% of unsupported Guarded controls. A 100 m leftward shift removed all remaining support from three of nine passages. |
| Is the result stable under a change of threshold or population weights? | [Threshold and omission analysis](PROJECTION_THRESHOLDS.md) | Equal passage weighting reduced coverage to 63.9%. No qualifying displacement under the declared criteria. |
| Does apparent model superiority persist on paired observations? | [Matched warning counts](metrics/projection_thresholds.csv) | The nominal warning difference reversed on the subset with identical usable packets. Assignments may differ. |
| Did 189 calibrated false warnings represent separate failures? | [Motion and concentration audit](PROJECTION_MOTION.md) | One recording contributed 188. Screening reduced coverage to 65.3% and left just one new 25 m forward warning. |
| Does screening the calibration set change the result on the same test observations? | [Crossed calibration and test selection](PROJECTION_REFIT.md) | Rightward response rose from 26.7% to 94.5% but false warnings increased from one to 149. The fitted threshold remained unstable for Silhouette. |
| Can extra cameras recover depth? | [Measured stereo replay](ANCHOR_DEPTH.md) and [third-bearing sensitivity](THIRD_BEARING.md) | Camera B is simulated at a separate location. Camera C supplies analytical rays. Neither establishes practical rooftop geometry. |
| Can the method diagnose a navigation fault on a public video? | [Real footage and timing analysis](FLIGHT_RESEARCH.md) | One apparent 99 m gap can be explained by changing the assumed alignment by 1.44 s. No verified cause. |

The [analytical signed distance study](VIEW_BEARING.md) quantifies the contribution of a forward displacement to the measured distance from the bearing plane. Run `python -B -m airwatch.view_bearing` to reproduce its 75 aggregate rows.

## Outstanding evidence

The [prospective rooftop protocol](ROOFTOP_VALIDATION.md) specifies independent calibration, exposure timestamps, report capture and flight-level analysis. The initial visit is for feasibility. Preserve the fixed-threshold baseline and report field results separately from simulation and online footage. No independently qualified field session is included in the results above.
