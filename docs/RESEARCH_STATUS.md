# Research status · 2 January 2027

[Manuscript](../paper/manuscript.pdf) · [One-page outline](../paper/outline.pdf) · [Editable LaTeX with figures](../paper/PLANS-LaTeX.zip) · [Build instructions](../paper/README.md) · [Evidence index](PAPER_EVIDENCE.md) · [Ticket history](TICKETS.md)

**Working manuscript checked on 2 January.** The [paper](../paper/manuscript.pdf) asks which position errors a fixed camera can reveal in simulated 1 Hz ADS-B reports. We selected tracks from imagery alone and compared shifted and unshifted copies of the same reports. Each of the [nine simulated passages](TRAINING_PHASE.md) repeated motion seen during detector development. The [public results and typeset pages](#verification) can be checked without the recordings.

* **Detection.** Of 15,840 scheduled windows, [756 warned without displacement](PAPER_EVIDENCE.md#how-to-read-table-i) (4.8%), 1,625 with 25 m forward (10.3%) and 11,102 with 25 m rightward (70.1%). All three comparisons used the same 11,102 usable windows. The forward shift introduced 920 warnings and cleared 51. The rightward shift introduced 10,346 and cleared none.
* **Direction.** Among replays that warned, the [first fit](PROJECTION_VECTOR_SCHEDULE.md) recovered the sign on 691 of 1,098 forward trials (62.93%) and 2,401 of 3,839 rightward trials (62.54%). Across all 5,280 replays, the fractions with both a warning and the correct sign were 13.09% and 45.47%, respectively.
* **Attribution.** Given the trajectory and error model, an [ideal observer](PROJECTION_IDEAL.md) using positions alone had a 50.56% probability of choosing correctly between two equally likely explanations for twelve scheduled receipts. These were 100 ms of added report age and a rearward shift proportional to speed. A disagreement alone cannot establish spoofing.

**Limits on detection.** [Section VI-B](../paper/manuscript.pdf#page=11) asks whether at least two thirds of scheduled windows were usable, at most 5% of usable controls warned and at least 90% of usable shifted windows warned. We chose these criteria after inspecting the response curves. With a cutoff calibrated on the original controls, only 20, 25 and 40 m to either side and 60 m rightward met all three. At 100 m both sides lost too much coverage to establish a minimum detectable displacement.

Pooling concealed differences between passages. We [varied the report errors, losses and jitter](PROJECTION_CONTROL_LIMITS.md) while retaining the same imagery. The calibrated cutoff met the pooled 5% limit in 57 of 64 repeats. In 32 of those 57, six of nine passages exceeded it. The [primary analysis](../paper/manuscript.pdf#page=6) used the original fixed threshold of five throughout.

**Next observations.** The [ten additional paths](VIEW_PANEL_STATUS.md) have analytical projections only. Storage limits interrupted recording before the first retained exposure. The next comparison needs the same paths rendered from both planned viewpoints, with optical selection fixed before consulting reported positions. The [MicaPlex pilot](ROOFTOP_VALIDATION.md) requires an independent check of camera pose, timing and aircraft identity. Measuring absolute position error also requires independent positions at the report epochs. The [frame timing calculation](ROOFTOP_PHASE.md) gives a design constraint for the pilot. Phone performance remains unmeasured.

[Camera results](#what-the-camera-comparison-establishes) · [Evidence by question](#evidence-by-question) · [Limits and remaining work](#limits-and-remaining-work) · [Verification](#verification)

## What the camera comparison establishes

A simulated fixed camera on the MicaPlex roof overlooks Daytona Beach International Airport. The optical tracker selects an aircraft without consulting the reports. The experiment projects simulated 1 Hz positions into the camera image and displaces copies of the reports while keeping the images, report noise and timing paired.

Section III-B describes the two image channels and how both anchor coordinates enter the temporal fit. The [measurement audit](OPTICAL_MEASUREMENT.md) traced both detector configurations to the archived replay. Removing type calls after detection preserved the 40 selections per profile, 16,203 Guarded observations and 16,182 Silhouette observations. Identification of the actual aircraft remains a separate question.

* **Coverage and controls.** Of 15,840 scheduled four-report windows, 11,102 were usable. There were 756 warnings without displacement, or 6.81% of usable windows. Unavailable windows have no decision. [Primary comparison](REPORT_PROJECTION.md)
* **Direction.** A 25 m rightward displacement triggered 10,346 new warnings, compared with 920 forward. This ordering held on all nine passages in 64 further simulations of report errors, losses and jitter. The camera viewed the aircraft nearly along their course. [Passage sensitivity](PROJECTION_MIX.md)
* **Repeated renderings.** Among 894 windows with identical reports, identical exposure times and quiet controls across five settings, 878 warned for a 25 m rightward displacement and remained quiet for a 25 m forward displacement in every setting. Those 878 represent 27.7% of 3,168 scheduled comparisons and only three passages. [Matched outcomes](PROJECTION_SKY_OVERLAP.md)
* **Geometry.** A 25 m forward displacement reached five scaled units at just 5 of 165 [ideal reference instants](PROJECTION_GEOMETRY.md). Of the 920 new warnings on measured windows, 882 occurred in the much larger group below five at the reference instant. The measured comparison includes the original residual and combines multiple reports.
* **Discrepancy magnitude.** Over 11,102 usable windows the signed distance from the bearing plane had a median absolute error of 1.68 m relative to the imposed 25 m rightward shift. This measures one component of the displacement. Even with exact bearings at the position epochs, the [median absolute error](PROJECTION_VECTOR_LIMITS.md) along the mean bearing on unshifted encounters was 71.58 m. All 188 unshifted warnings with an apparent lateral discrepancy of at least 25 m came from one recording. [Bearing estimates](PROJECTION_BEARING.md) · [Error concentration](PROJECTION_DISPLAY_REFERENCE.md)
* **Timing.** Exchanging 100 ms of added report age for a rearward shift proportional to speed changed only five of 11,102 decisions. For a 25 m step, 268 forward and 3,375 rightward responses preceded the control by the four-second deadline. These times omit camera delivery and processing. [Age comparison](PROJECTION_AGE_EQUIVALENCE.md) · [Onset](PROJECTION_ONSET.md)
* **Exposure timing.** Of 37,823 matched requests, 99.49% selected an exposure within 25 ms of the request, while 26.70% did so relative to the simulated position epoch. The [age correction audit](PROJECTION_CLOCK_AUDIT.md) separates calibration, jitter and frame selection. These repeated matches precede window screening.
* **Timing within a decision.** In 3,195 of 11,102 usable windows no contributing pair met the 50 ms tolerance against the simulated position epoch. This included 282 of the 920 new forward warnings. Adding 100 ms of age increased the count of windows without any such pair to 7,739. [Retrospective comparison](PROJECTION_EPOCH_SUPPORT.md)
* **Exact position time in simulation.** On 9,992 windows with four quiet controls, added age reduced forward warnings by 241 with estimated timing and by nine with an exact time for every position. The [replay](PROJECTION_TRUE_TIME.md) selected the nearest measured exposure on the same track. At nominal age 742 of 11,101 usable controls still warned with exact timestamps.
* **Ambiguous tracks.** The primary analysis withheld 15 recordings with tied optical candidates. Across 110,592 fixed assignments, the lowest unshifted warning rate was 8.07% using [common exposures](PROJECTION_SELECTION.md) and 8.55% using [each track's own exposures](PROJECTION_SELECTION_SUPPORT.md). No forced choice matched the original control rate.
* **Independent timing.** An ideal observer with the true trajectory chose correctly between 100 ms of added age and a speed-dependent rearward shift with probability 50.56% over twelve scheduled reports. Giving it a separate age measurement with a 100 ms standard deviation increased this to 94.29% with independent errors or 69.16% with one shared offset. These are [analytical probabilities](PROJECTION_TIME_INFORMATION.md) under specified noise models. No timing device was evaluated.
* **Camera alignment.** Of 920 new forward warnings, 172 persisted under [both exposure and alignment changes](PROJECTION_ALIGNMENT.md). At nominal times, 208 persisted in every direction of a one-unit image translation. Holding one direction throughout each recording [retained at least 420](PROJECTION_DIRECTION.md). Different windows can lose their warnings at different directions.

## Evidence by question

### Direction and uncertainty

The [lateral reversal comparison](PROJECTION_VECTOR_REVERSAL.md) in [Section VI-A](../paper/manuscript.pdf#page=11) used two copies of each history, one shifted 25 m to the left and the other 25 m to the right. In 3,445 complete encounters both copies first warned at 6 s. The fitted component across the course had the correct sign under both shifts in 32.95% at 6 s, 66.39% at 10 s and 90.13% at 14 s. Between 6 and 14 s, 2,071 gained this property and 101 lost it. The [plan](PROJECTION_VECTOR_REVERSAL_PLAN.md) specifies how we kept the sample fixed. Completeness is known only in retrospect.

[Section VI-A](../paper/manuscript.pdf#page=11) compares [the same number of pairs](PROJECTION_VECTOR_SPAN.md) over different intervals. We varied which two to four pairs entered each fit. Both signs were correct in 32.95% with the earliest pairs, 40.46% with the latest and 91.26% with pairs spread across the encounter. The first and last selected receipts were on average 2.67 s apart with the earliest pairs and 10.66 s apart with the spread selection. This improvement held in all nine passages. The small advantage over using all pairs reversed when we omitted the last passage. These are retrospective fits to the same simulated histories.

The [follow-up analysis](PROJECTION_VECTOR_FOLLOWUP.md) kept all 5,280 replays. [Section IV-E](../paper/manuscript.pdf#page=4) specifies a common first warning and a new pair in the last four seconds for the exploratory 8 s update. No additional warning was required. At the first warning and 4 and 8 s later, the fits gave both lateral signs correctly in 24.03%, 47.23% and 60.76% of scheduled replays. At 8 s, 3,208 of 3,657 updates (87.72%) gave both signs correctly. [Section VI-A](../paper/manuscript.pdf#page=11) and the [outline](../paper/outline.pdf) separate these denominators. Of those updates, 566 coincided with or followed an unshifted warning. The [plan](PROJECTION_VECTOR_FOLLOWUP_PLAN.md) records why we required a common first warning but allowed later decisions to differ.

The [projected intervals](PROJECTION_VECTOR_SUPPORT.md) in [Section VI-A](../paper/manuscript.pdf#page=11) and the [outline](../paper/outline.pdf) qualify the two-sign result. At 8 s none of the 3,657 updates placed both intervals wholly on their respective sides of zero. The smallest nominal half width was 27.98 m and the median was 36.61 m. An individual interval did exclude zero on the correct side in 809 rightward and 993 leftward trials, on disjoint sets of replays. The [plan](PROJECTION_VECTOR_SUPPORT_PLAN.md) specifies how we propagated the simulated report errors. The model omits optical and timing errors. Selecting by a warning can change coverage.

[Section VI-A](../paper/manuscript.pdf#page=11) compares the original projection with a nominal 95% interval for the [single lateral component](PROJECTION_VECTOR_COMPONENT.md). The latter resolved both signs in 49 of 3,657 updates (1.34%). Misses of the imposed value increased from 126 to 257. Weighting reports by their covariance in a separate check gave 110 supported pairs (3.01%) and 266 misses. Only three of the nine passages contributed any supported pairs. The [plan](PROJECTION_VECTOR_COMPONENT_PLAN.md) specifies how we separated the effects of fitting and projection on identical updates. These counts do not establish calibration after a warning.

In the [498 complete encounters](PROJECTION_VECTOR_SIGN.md) with new warnings under both shifts, the final fit recovered the sign on 368 forward and 459 rightward trials. The [first-warning comparison](PROJECTION_VECTOR_FIRST.md) reverses this ordering. Section V-G reports 402 correct forward and 286 correct rightward signs at the respective first warnings in those same encounters. All rightward trials warned at the first opportunity, but 380 forward warnings first appeared later. At the common 6 s cutoff the counts were 298 and 286. Section VI-A explains why the comparison remains retrospective. Processing delay is excluded.

On the [full schedule](PROJECTION_VECTOR_SCHEDULE.md), the first warning gave the correct sign in 691 of 5,280 forward replays (13.09%) and 2,401 of 5,280 rightward replays (45.47%). These counts include controls that warned at the same or an earlier time. In 602 unshifted replays at least one window warned. A further 1,441 had no usable window.

[Figure 3](../paper/manuscript.pdf#page=8) compares [passage rates](PROJECTION_VECTOR_SCHEDULE.md#how-much-did-pooling-conceal) with and without conditioning on a warning. A rightward shift yielded a warning with the correct sign more often on eight passages and equally often on one. Among replays that warned, the rightward fraction was lower on six passages. On one passage all ten forward warnings gave the correct sign, but the other 950 replays had no forward warning. The rightward shift gave 706 correct signs in 960 warnings. This comparison uses each stream's first warning.

The [one-page outline](../paper/outline.pdf) separates new warnings per window and per encounter, signs at first warning across the full schedule and signs at the end of the paired encounters. It identifies the information available to the ideal observer and distinguishes the ten additional paths with exact image points from the proposed rooftop test.

The [abstract](../paper/manuscript.pdf#page=1) distinguishes correct signs among first warnings from correct signs at first warning per scheduled replay. The [outline](../paper/outline.pdf) shows both denominators. The [conclusion](../paper/manuscript.pdf#page=12) notes that the first-warning counts include replays in which unshifted reports also warned. [Section IV-E](../paper/manuscript.pdf#page=4) defines the interval projection and [Section V-G](../paper/manuscript.pdf#page=7) reports how often these intervals contain zero. Section VI-A explains why the nominal level gives no guarantee after selection. The [introduction](../paper/sections/introduction.tex) explains why a unique track selection still needs an independent identity check.

### Matched reports and concentration of warnings

Table I reports matched windows, gains and losses. The [warning balance](PROJECTION_BALANCE.md) separates the net change on identical reports from changes in unmatched windows. At 100 m rightward the total rose by 7,138 warnings. Only 5,973 were gains on matched quiet controls. The other 1,165 came from the difference between unmatched warning counts. At 25 m forward the 920 gains and 51 losses explain the entire raw change of 869.

Section V-B shows that [five recordings](PROJECTION_CONCENTRATION.md) accounted for 51.72% of unshifted warnings from 11.86% of usable windows. Six accounted for 56.41% of new forward warnings from 13.94% of quiet windows. With the two sets fixed, they contributed 48.78% and 51.88% of those events over 64 further draws of the reports. All draws reused the same imagery.

[Table II](PROJECTION_ANCHOR_GROUPS.md) shows the effect of replacing the measured image point. Unshifted warnings fell from 391 to 197 in the five recordings and from 365 to 360 elsewhere. Among 10,312 windows quiet at both points the 25 m forward shift triggered 904 warnings at the measured point and 801 at the reference point. Six recordings supplied 462 of those 801. This check uses the simulated position at exposure and cannot establish optical identity.

### Report age and timing uncertainty

Section V-J reports [timing-only power](PROJECTION_AGE_DECISION.md). This calculation fixes the chance of mistaking a 100 ms delay for a speed-dependent rearward shift at 5% per nonempty sequence. For twelve scheduled updates and 100 ms standard deviation, the chance of identifying the shift when present was 93.32% with independent errors, 38.34% with half the variance shared and 25.95% with a common offset. These are conditional model probabilities. No independent timing device was evaluated.

The [covariance sensitivity calculation](PROJECTION_AGE_CALIBRATION.md) in Section V-J shows why the 5% limit requires calibration. If the rule assumes independent errors but all reports share a single offset, it mistakes the delay for a displacement in 18.18% of nonempty four-update intervals and 30.16% of twelve-update sequences. These are model probabilities under delay, separate from the camera warning rate.

Sections II-B and VI-D distinguish report applicability from the time at which coordinates were sampled. An accurate timestamp cannot by itself show that the position was current. If a timing source has the same distribution under delay and displacement, its power equals its false displacement probability. The [calculation](PROJECTION_AGE_DECISION.md) assumes the source actually responds to the added age.

Sections IV-G and V-I of the [revised paper](../paper/manuscript.pdf) connect the [calibration omissions](PROJECTION_OMIT.md) to the optical results. Only 1,848 of 1,920 omissions retained a correction. With the same weights on both sides, the mean signed error stayed at −14.18 ms by construction while the mean absolute error rose from 53.03 to 62.01 ms. The [review notes](../paper/README.md#interpreting-the-calibration-comparison) distinguish missing estimates from changes in the warning itself.

The [manuscript](../paper/manuscript.pdf) reports opposite changes in forward and rearward response when comparing timing corrections. Sections IV-G and V-I restrict this result to a retrospective comparison on matched reports. See the [denominators and paired counts](../paper/README.md#reading-the-signed-timing-result).

Section V-I now reports all three weighting schemes. [The paper](../paper/manuscript.pdf) distinguishes the mean difference across the nine passages (+1.15 percentage points) from the mean across the two alignment groups (−0.16 points). Neither grouping estimates the timing accuracy of a field system.

[Balancing which correction was closer](PROJECTION_OMIT.md#which-correction-was-closer-more-often) reversed the sign of the forward difference. The larger correction was closer in 4,328 of 7,089 matched quiet windows. With equal weight on the two groups the forward difference changed from +0.52 to −0.16 percentage points and the rearward difference from −0.73 to −0.30. The timing comparison is retrospective.

[Omitting each passage](PROJECTION_OMIT.md#sensitivity-to-the-mix-of-passages) left pooled changes of +0.14 to +0.72 percentage points forward and −1.03 to −0.61 rearward. The 7,089 matched quiet windows represented 44.75% of the schedule. Six passages showed an increase forward and eight a decrease rearward. The ranges describe the existing passages only.

### Camera pose and reported course

The [rooftop rehearsal](ROOFTOP_PROJECTION.md) projects each original and a copy shifted 25 m along the reported ground track. The [score check](ROOFTOP_SCORE.md) verifies the warning on the same frozen optical track. In the constructed example the raw warning count increases by one while the matched count stays unchanged. Two shifted points leave the image. No field recording has qualified.

Section VI-D now specifies the [survey check](ROOFTOP_PROJECTION.md#checking-the-fixed-pose), including the sign and the proposed limit of one scaled unit at each landmark. A missing or excessive residual disqualifies a recording from precision comparison while retaining its scheduled windows. The [two-direction rehearsal](ROOFTOP_PROJECTION.md#comparing-directions) distinguishes gains on the reports available in each direction from gains on identical reports in all three conditions. The proposed field offsets use reported ground track.

In Section VI-D the [course sensitivity comparison](PROJECTION_COURSE.md) rotates the axes used to impose each 25 m shift. Of the original 920 forward gains, 59 persisted at all nine angles. At 10° counterclockwise the net decrease of 57 combined 797 losses and 740 additions. Rightward gains remained at 10,346 throughout. No report changed membership. This simulation does not measure actual course error.

The [smaller offsets](PROJECTION_COURSE.md#how-much-rotation-changes-the-warning-set) retained 732 original forward gains at both signs of 1°. Checking only zero and both signs of 10° gave 62 persistent gains. Three of these failed at an intermediate sampled angle.

The [continuous rotation comparison](PROJECTION_COURSE_INTERVAL.md) in Section VI-D retained 732 of 920 original forward gains throughout ±1° and 58 throughout ±10°. One window warned at all nine sampled angles but had a quiet score between them. The 10,346 original rightward gains persisted throughout ±10°. Each rotation was common to all reports within a window.

### Calibration aircraft and exposure selection

The [score decomposition](PROJECTION_OMIT.md#how-exposure-choice-enters-the-warning-score) explains why the change in the unshifted score cannot account for all of the changes after displacement. The control score decreased in 33 of the 215 newly warned forward comparisons and increased in 23 of the 144 cleared rearward comparisons. In these cases the interaction between measured image motion and projected displacement reversed the sign of the change.

[Reversing the 25 m displacement](PROJECTION_OMIT.md#reversing-the-direction-of-displacement) reversed which correction triggered a warning. The larger correction alone warned in all 215 forward disagreements. The smaller alone warned in all 144 rearward disagreements. The two sets overlapped in 11 windows. On the same 7,089 windows with distinct alignment errors and quiet controls, the more accurate exposure timing gave 37 more forward warnings and 52 fewer rearward warnings.

[Closer timing](PROJECTION_OMIT.md#does-better-timing-imply-more-warnings) reduced control warnings from 492 to 471 in 7,597 windows where the two alternative corrections differed in mean absolute exposure error. In 7,089 with quiet controls throughout, 126 forward warnings occurred only at the better alignment and 89 only at the worse one. All 215 occurred at the larger age correction. The actual simulated position epochs entered this check after scoring.

[Counting each original window once](PROJECTION_OMIT.md#which-warnings-persisted-under-every-omission), 741 of 920 forward gains and 9,530 of 10,346 rightward gains persisted under every single calibration omission. Across the 9,530 windows with identical reports and quiet controls throughout, the smaller, original and larger corrections gave 741, 845 and 956 forward warnings. All 9,530 warned to the right in every case. The four omissions for each window share simulated inputs.

[Replaying four calibration omissions](PROJECTION_OMIT.md#effect-on-the-optical-comparison) per original window gave 63,360 comparisons. The number of new forward warnings fell by 148 overall but rose by 26 on the same reports with quiet controls under both corrections. Losing a correction removed 1,953 previously usable comparisons. Repeated comparisons reuse the original imagery.

[Omitting one calibration aircraft](PROJECTION_OMIT.md) left 1,848 of 1,920 comparisons with an age estimate. For these same comparisons, mean absolute error increased from 53.03 to 62.01 ms while the mean signed error stayed at −14.18 ms. The latter follows from the symmetry of the median over four omissions. The omissions share the same simulated inputs.

[Section III-E](../paper/sections/design.tex) now states the calibration geometry, assumed correspondence and error model. The analytical stereo observations supplied timing information only. The reported target position was compared with one rendered camera view.

[Reconstructing the calibration turns](PROJECTION_CLOCK_AUDIT.md#from-analytical-stereo-observations-to-480-corrections) accounts for all 480 corrections. Only 642 of 960 turn combinations supplied estimates. After excluding each target, 456 corrections had four contributing aircraft and 24 had three. These were analytical observations with known correspondence and a shared nominal delay. They do not establish that the same information would be available on the roof.

[Section V-I](../paper/sections/results.tex) distinguishes a tie between available observations from a missing detection. Requiring a detection on the [nearest recorded frame](PROJECTION_PICK.md#requiring-the-nearest-recorded-frame) reduced usable windows from 11,102 to 11,055. Three control warnings became unavailable and two previously quiet controls warned after removing pairs. Forward gains fell from 920 to 919. Of the 46 fewer rightward gains, 44 lost coverage and two acquired a control warning. The original Table I comparison uses the nearest detection on the selected track.

An [exposure audit](PROJECTION_PICK.md) recovered the original image assignment for all 37,823 simulated matches. In 240 matches the selected track supplied a different frame from the nearest recorded exposure. These pairs fell in 200 usable windows, which accounted for two of 920 new forward warnings. The original decisions were left unchanged.

[Section V-A](../paper/sections/results.tex) assigns each of the 4,738 unavailable control windows to the first step leaving fewer than two pairs. The [counts](PROJECTION_SUPPORT.md) are 4,320 tied selections, 205 windows lost to packet loss, nine to missing exposures and 204 to missing observations on the selected track. The proposed field procedure in Section VI-D therefore checks timing on both the recording and the track. These simulated counts used the original timing rule.

### Matching images to reports

The [exposure check](ROOFTOP_TRACK.md) reconstructs the nearest observation on the selected track for each contributing report in both pilot conditions. The constructed recording has 12 bounded pairs. Nine remain eligible on the track, three windows retain timing support and two use identical reports. No field results enter these counts.

Section VI-D specifies how the [rooftop pairing check](ROOFTOP_PAIRED.md) retains missed comparisons and repeated recordings. It distinguishes gains per scheduled window from gains per matched window with a quiet original. In a constructed example the total warnings rise from one to two, yet on identical reports there is one gain and one loss. The remaining comparison used different reports. No field data entered this rehearsal.

The [proposed rooftop audit](ROOFTOP_SOURCES.md) now checks which event each timestamp describes and records shared clock references. Removing six of twelve time bounds in the generated example leaves all three windows eligible because each retains two pairs. Three missing bounds in the same window instead reduce coverage to two windows. These are software checks only.

[Section V-I](../paper/README.md#timing-comparisons-in-sections-iv-and-v) follows the comparisons from 37,823 matched pairs to 37,536 pairs used in a score. The 11,092 windows usable under all allowed frame choices and the 10,710 matched by report index across timing rules answer different questions.

[Table IV](PROJECTION_TRUE_TIME.md) retains 9,992 of the 10,710 matches with four quiet controls. After adding 100 ms of age, the net loss for a 25 m forward shift fell from 241 with estimated timing to nine with exact timing. This difference of 232 warnings is 2.32 percentage points. Only ten windows lost a warning under both rules.

The [64 further simulations](PROJECTION_TRUE_TIME_REPEATS.md) changed the target reports while preserving the original nine passages, optical tracks and donor clocks. With four quiet controls the difference between the changes in forward warning rate averaged 2.25 percentage points, with a standard deviation of 0.24. Giving the passages equal weight raised the mean to 3.99 points.

The [control selection check](PROJECTION_TIMING_SELECTION.md) in Sections V-I and VI-C retains all matched reports. Counting every warning for 25 m forward gave a mean difference of 2.14 points. Counting only new warnings relative to each condition's control gave 1.90 points. All three comparisons gave positive differences in all repeats. For 25 m rightward, changes in new warnings came entirely from the controls. Changes in unshifted warnings had no consistent sign. These comparisons cannot determine the cause of a discrepancy.

Section IV now identifies the populations for [Tables I–VI](../paper/README.md#verify-the-published-evidence) before the results. Section V-I reports how often the images contributing to a warning fell within 50 ms of the simulated position epochs. Section VI-D proposes an independent [interval check](ROOFTOP_EPOCH.md) for the pilot. The synthetic timing records verify the procedure only.

Section VI-D and the [rooftop protocol](ROOFTOP_VALIDATION.md) distinguish timing coverage, frame selection and warning stability. The [worked example](ROOFTOP_EPOCH.md) shows how a 1 ms change takes the largest possible separation from 50 to 51 ms. A [three-report example](ROOFTOP_EPOCH.md#two-stable-pairs-can-accompany-a-change-in-the-warning) retains two exposures and all three reports while the third frame changes the warning. Both use constructed measurements.

Section V-I reports a different pattern on the [simulated optical tracks](PROJECTION_FRAME_SUPPORT.md). Over ±25 ms, 825 of 828 persistent new forward warnings retained their reports with no exposure choice fixed throughout. The supplementary analysis at ±1 ms found no fixed pair in 397 of the original 920 forward warnings. The discrete clock schedule puts some requests exactly midway between frames. The frequency of such ties on the roof remains unknown.

The [starting alignment comparison](PROJECTION_FRAME_PHASE.md) in Sections IV-G and V-I tests this dependence directly. The ±1 ms interval lost 36 of the 920 new forward warnings at the original alignment. Varying the initial request time over one frame period gave a mean of 3.54 losses from 909 initial warnings. The loss count ranged from zero to 44. This calculation holds the images and tracking fixed.

The abstract and Sections III-E and V-I now distinguish the timing and target observations. The [timing rule comparison](PROJECTION_CLOCK_RULES.md) separates the single target camera from the analytical stereo observations used to estimate delay. On 9,385 matched windows quiet under all three rules, a 25 m forward shift introduced 818 warnings with estimated age, 824 with the known 500 ms setting and 149 using receipt time. The first two sets differ on 128 decisions. The rightward shift introduced 9,385 warnings under every rule.

## Limits and remaining work

The 55 recordings repeat nine simulated passages. Each had some [overlap with the detector development schedule](TRAINING_PHASE.md). At 1,090 of 1,179 evaluation instants, the training cache included the same aircraft within 50 ms of its simulated circuit phase. This establishes repeated motion. The images could differ. The evaluation reuses 864 report schedules across 5,280 replays, with three windows per replay.

The [ten additional paths](VIEW_PANEL_STATUS.md) have analytical projections only. Storage constraints stopped the planned image acquisition before the first retained exposure. A [real landing](FLIGHT_RESEARCH.md) has uncertain timing and cannot validate absolute position error. The results do not identify spoofing or jamming as the cause of a discrepancy.

The [signed-distance check](PROJECTION_BEARING.md) found no reversal of inferred approach direction under any 25 m shift. The 188 leftward sign errors concern distance from the bearing plane. Sections IV-E and V-G compare the [horizontal fits on the same 498 newly warned encounters](PROJECTION_VECTOR_SIGN.md#the-same-warned-encounters). The forward component had the correct sign in 368 trials and the rightward component in 459. On all 2,971 new rightward warnings the corresponding count was 2,809. These fits used the full encounter, which can include reports after the warning.

### Ten additional paths with analytical projections

With [exact image positions](VIEW_GEOMETRY.md), moving the camera from near the flight axis to an oblique site increased new warnings for 25 m forward from 163 to 2,214 per 2,880 scheduled windows. On the 2,746 windows with identical reports and quiet controls at both sites, the counts were 160 and 2,205. This calculation assumes a measurement is available at each required time.

Of the 2,045 matched windows that gained a forward warning, 2,015 retained the warning for a separate 25 m rightward shift. Another 29 lost the rightward warning and one had none in either view. The [paired analysis](VIEW_DIRECTION.md) also checks whether the same windows gain a forward warning when report age increases by 100 ms.

At the oblique site, 100 ms of unreported age also [changed warnings for lateral shifts](VIEW_LATERAL_AGE.md). Among 2,692 windows quiet in all four controls, 636 warnings disappeared when the added age opposed the shift in the horizontal bearing calculation. For the opposite shift 73 warnings appeared. All changes came from four paths. This is a retrospective calculation with exact image points.

The [threshold margin check](VIEW_AGE_MARGIN.md) traced all these changes to the four paths with greater speed and longer midpoint range. For the opposed shift the nominal score had a median of 6.16 on those paths and 11.57 on the other six. The change in the residual vector had a median length of about 1.46 units in both groups.

[Sections IV-I](../paper/manuscript.pdf#page=5) and [V-L](../paper/manuscript.pdf#page=10) bound the result under an [image error of at most one scaled unit](VIEW_LOCALIZATION.md). With all images available, the oblique advantage for a 25 m forward shift was at least 40.90 percentage points. With 100 ms of extra report age this falls to 28.85 points, positive on seven of ten paths. At that age the bounds on unshifted warnings in the oblique view span 42 to 353. Neither the assumed error radius of about 4.414 pixels nor uninterrupted image availability has been established on these paths.

[Section V-L](../paper/manuscript.pdf#page=11) then allows [one missing observation](VIEW_GAPS.md) per block of four image requests. Each gap affects all 96 histories of a path. With the same error bound at least 2,634 windows remained usable. The oblique view gave at least 921 more new warnings per 2,880 scheduled windows at nominal timing and at least 597 more with 100 ms of extra age. In the latter condition the oblique control warning bounds were 36 and 445. This calculation assumes a correctly associated track.

### Proposed rooftop measurements

The next evaluation needs unseen rendered paths and a [synchronized rooftop pilot](ROOFTOP_VALIDATION.md). Section VI-D proposes using withheld landmarks, independent timing checks, blinded track review and explicit counts of missing observations. The [version 2 timing example](ROOFTOP_EPOCH.md) derives a position interval per update from a separate timestamp or an independent bound on age at first receipt. All examples are synthetic. An independent reference trajectory is necessary for absolute position errors.

The [camera timing calculation](ROOFTOP_PHASE.md) in [Section VI-D](../paper/manuscript.pdf#page=12) leaves a 15 ms allowance for separation of the two midpoints in the worked example. At exactly 30 frames/s with a complete track and perfectly periodic 1 Hz epochs, 90% of initial phases qualify in all three windows. With a fresh independent phase at each receipt the calculation would give 98.89%. These are ideal schedules. Field coverage and the stability of any warning require the measured timestamps.

The [rooftop sign protocol](ROOFTOP_FIRST_SIGN.md) defines the window cutoff, fit, numerical rank test and failure counts for Section VI-D. When the shifts applied to individual reports vary, the sign diagnostic is separate from the fixed-shift comparison in Fig. 3.

The [exact rooftop estimator](ROOFTOP_FIRST_SIGN.md#reproduce-the-estimator-checks) matched both components of the simulation fit within 10⁻⁹ m on 176 constructed, well-separated sets of rays. This is a numerical consistency check only. Hand examples cover vertical and parallel bearings and put a singular value ratio exactly on the acceptance boundary.

The [constructed version 4 rehearsal](ROOFTOP_FIRST_SIGN.md#run-the-constructed-rehearsal) now carries the first three validated pairs through a forward warning at 6 s and a positive fitted sign. The original first warns at 10 s and the rightward copy stays quiet. These are checks on a constructed example. A shift applied to the reports preserves their original unknown errors.

### Uncertainty at the first warning

The [first-warning ellipse analysis](PROJECTION_VECTOR_ELLIPSE.md) found that all 3,839 rightward warning ellipses excluded the origin but 3,630 projected intervals contained zero along the shift axis. Only 20 forward and 110 rightward intervals were strictly positive. One passage supplied 96 of the 102 negative forward intervals, 96 of the 99 negative rightward intervals and 96 of 152 control exclusions. Report covariance alone cannot calibrate uncertainty after optical selection and warning.

[Section V-G](../paper/manuscript.pdf#page=7) and the [matched analysis](PROJECTION_VECTOR_OVERLAP.md) trace all three sets of 96 events to the same histories of one recording. The fits drew on 46 distinct exposures. Replacing the optical point by the projected aircraft origin at those exposures cleared all 96 control and all 96 forward warnings in the original windows. All 96 rightward warnings persisted, but only one projected interval became strictly positive. Section VI-A explains why this diagnostic cannot distinguish a misplaced image point from a wrong track.

[Section V-G](../paper/manuscript.pdf#page=7) reports the [overlap in imagery](PROJECTION_SHARED_FRAMES.md) between two analyses. Of 188 large unshifted lateral estimates, 96 occurred at the first simultaneous warning and 92 later in the same histories. All 46 exposures used in the corresponding fits appeared among the 73 lateral exposures. The recording was the same in both analyses.

The [planned comparison of axes](PROJECTION_VECTOR_AXES_PLAN.md) asks why the signed distance and fitted vector can disagree at the same warning. It separates the observations used, the estimator and the scoring direction. These are exploratory checks on the existing recordings.

[Section V-G](../paper/manuscript.pdf#page=7) compares [two projections of the same fit](PROJECTION_VECTOR_AXES.md). For a 25 m rightward shift, all 3,839 first-warning fits had the correct sign across the mean camera bearing. Projecting each fit onto the imposed shift reversed 1,438 signs. For a 25 m leftward shift it reversed 1,132 correct signs and corrected 96. The interval across the bearing excluded zero at 123 of 602 unshifted warnings. Its nominal level does not describe coverage following selection.

[Section V-G](../paper/manuscript.pdf#page=8) now reports [distance across the camera bearing](PROJECTION_NORMAL.md). For either 25 m lateral shift the estimate was within 5 m of its target at 3,574 of 3,839 first warnings, or 67.69% of all 5,280 replays. Both shifts used the same observations. The forward projection had a median magnitude of 3.79 m, below the 5 m comparison threshold. In controls the median absolute error was 1.82 m and the 90th percentile was 75.65 m.

In the [exploratory zero comparison](PROJECTION_NORMAL.md#would-reporting-zero-also-meet-the-criterion), a constant estimate of zero was within 5 m of the projected target at all 1,098 forward warnings and at none of the 3,839 warnings for either lateral shift. The scalar estimate was closer at 867 forward warnings and 3,743 warnings for each lateral shift. The tolerance alone cannot establish sensitivity to a 25 m forward displacement.

### Independent position references

The [rooftop distance protocol](ROOFTOP_DISTANCE.md) separates the measurement from the known change on a shifted copy and error against independently timed reference positions. On fixed pairs the reference error bound depends on the sum of the reference radii and the observed bearings. Hand examples and 176 generated sets verify the calculation. There are no measured rooftop trajectories in this comparison.

The [paired rehearsal](ROOFTOP_DISTANCE.md#constructed-example) reports +9.96 m at the original warning and −24.94 m on the forward copy of the constructed encounter. Different warning times give five and three pairs, respectively. The [command](../airwatch/rooftop_paired.py) keeps counts in fixed categories and makes no field accuracy claim.

[Section IV-E](../paper/manuscript.pdf#page=4) defines two transverse distances. One is the imposed shift projected across the observed bearing. The other includes the original position error at each report epoch. [Section V-G](../paper/manuscript.pdf#page=8) scores the same simulated measurements against both. [Section VI-D](../paper/manuscript.pdf#page=12) specifies the independent positions needed for the latter comparison on the roof.

The [proposed rooftop scoring rule](ROOFTOP_DISTANCE.md#scoring-a-bounded-reference) distinguishes measurements without an independent reference, unresolved error intervals and unavailable estimates. Seven [constructed checks](../airwatch/test_rooftop_reference.py) include all 625 combinations of four estimates across five outcome categories. The limits concern the recorded sample. No field data entered this calculation.

The [reference precision plan](PROJECTION_REFERENCE_PRECISION_PLAN.md) distinguishes a reference centered on the simulated position from all allowed placements of that center. It sets out two comparisons on fixed observations. One asks whether the absolute error is within 5 m. The other asks whether the measurement is closer to the target than zero.

[Section VI-D](../paper/manuscript.pdf#page=12) reports the [simulated sensitivity analysis](PROJECTION_REFERENCE_PRECISION.md). A hypothetical 1 m radius preserved all 1,002 forward estimates within 5 m of the transverse discrepancy. Of 1,098 first warnings, 591 still favored the measurement over zero throughout all admissible intervals, 96 favored zero and 411 were unresolved. The 591 joint outcomes constitute 11.19% of the 5,280 forward replays. The count was 3,743 of 5,280 for either lateral shift. The reference precision of an actual instrument remains unknown.

The [private comparison](ROOFTOP_DISTANCE.md#review-against-independent-positions) can now apply these bounds after all warnings and measurements are fixed. The [integration checks](../airwatch/test_rooftop_review.py) cover missing observations, independent identities, a mismatched report epoch and changes to the reference trajectory. The supplied example is artificial.

The [comparison with zero](ROOFTOP_DISTANCE.md#compare-the-measurement-with-zero) gives lower and upper counts for the two criteria on the same estimates. The actual field calculation uses the documented uncertainty once. The [tests](../airwatch/test_rooftop_ranking.py) include 1,848 constructed combinations of measurement and error intervals.

The [planned reference comparison](PROJECTION_NORMAL_REFERENCE_PLAN.md) evaluates both targets at the same simulated first warnings. It separates the distance of the aircraft origin from the measured ray at exposure, motion between epochs and the simulated position noise. The first calculation concerns the image measurement and can include an association error.

[Section VI-A](../paper/manuscript.pdf#page=11) interprets the [control comparison](PROJECTION_NORMAL_CONTROL.md) under the [exploratory plan](PROJECTION_NORMAL_CONTROL_PLAN.md). For 25 m forward, restricting the evaluation to warnings preceding any observed control warning increased the fraction within 5 m of the transverse report discrepancy from 91.26% to 100%. The fraction of scheduled replays with a retained measurement within 5 m fell from 18.98% to 11.74%. Each measurement stayed fixed. The second sample excludes all 96 large errors and 382 qualifying measurements.

The [paired reference comparison](PROJECTION_NORMAL_REFERENCE.md) held the estimated distances fixed. For a 25 m lateral shift, the median absolute error was 1.76 m against the imposed component and 0.37 m against the full transverse report discrepancy. For the latter target, every error above 5 m occurred in the same 96 histories of one recording across all four streams. The result changes the quantity being scored. It gives no evidence of improved detection or independent field performance.

## Verification

The 2 January check used a clean copy of the public sources and aggregate tables. All 461 manuscript tests passed under both Python 3.12.4 and 3.13.0. In a separate copy, changing the control counts caused the consistency check to fail under both versions. The 23 test commands below also passed under Python 3.13.0 (315 test executions, with some overlap). These checks do not repeat tracking on the original recordings.

The [offline build](../paper/README.md#build) regenerated the four figures and reproduced the 15 files in the portable package byte for byte. All 13 pages matched the distributed PDFs at 120 dpi, including the outline. The creation dates differed. The [page comparison](../paper/README.md#check-that-the-pdf-downloads-match-the-source-archive) reproduced the pages a second way, starting directly from the published ZIP.

Run `python -I -S -B paper/verify.py` from the repository root for the [public manuscript checks](../paper/README.md#verify-the-published-evidence). On success they print the [three main comparisons](../paper/README.md#three-questions-in-the-paper) using only standard Python. Run `python -B -S -m airwatch.paper_overview` for the comparisons alone. The longer list below also exercises calculations that use numerical libraries.

The optional [navigation check](../paper/verify_navigation.py) uses pypdf to locate references and captions in the published PDF and to check Markdown links to manuscript pages. The [reading guide](../paper/README.md#verify-the-published-evidence) records the current page numbers. Table VI is first mentioned in Section IV-I on page 5 and appears on page 11.

All twelve manuscript pages and the one-page outline were inspected after compilation. The source package includes four vector figures and the corresponding LaTeX files. The [public audit](PAPER_EVIDENCE.md#verify-the-public-evidence) checks 4,143 aggregate rows across 15 tables and three original evidence plot inputs. Separate [figure tests](../airwatch/test_projection_figure.py) check the nine passage contrasts and summary rows in Fig. 3. Replaying individual optical observations requires the private archives.

~~~powershell
python -B -S -m airwatch.paper_audit
python -B -S -m airwatch.projection_epoch_support
python -B -S -m unittest airwatch.test_projection_epoch_support
python -B -S -m unittest airwatch.test_projection_timing_selection
python -B -m unittest airwatch.test_projection_timing_selection_study
python -B -S -m unittest airwatch.test_paper_package airwatch.test_projection_figure airwatch.test_bearing_figure
python -B -S -m unittest airwatch.test_paper_audit airwatch.test_projection_onset_figure airwatch.test_projection_support_figure
python -B -m unittest airwatch.test_rooftop_manifest airwatch.test_landmarks airwatch.test_align_exposures airwatch.test_image_session
python -B -S -m unittest airwatch.test_rooftop_epoch airwatch.test_rooftop_boundary airwatch.test_rooftop_coverage airwatch.test_rooftop_interval
python -B -m unittest airwatch.test_projection_clock_audit airwatch.test_lag_motion airwatch.test_lag_pool airwatch.test_pixel_clock airwatch.test_report_projection
python -B -S -m unittest airwatch.test_projection_true_time_summary airwatch.test_projection_true_time_joint airwatch.test_projection_true_time_repeats
python -B -m unittest airwatch.test_projection_true_time airwatch.test_projection_repeats airwatch.test_projection_true_time_repeats_study
python -B -S -m unittest airwatch.test_view_localization airwatch.test_view_localization_summary
python -B -m unittest airwatch.test_view_localization_study

python -B -m unittest airwatch.test_training_phase airwatch.test_single_replay airwatch.test_single_schedule airwatch.test_view_geometry
python -B -m unittest airwatch.test_view_panel airwatch.test_view_panel_stats airwatch.test_view_bearing airwatch.test_view_onset
python -B -m unittest airwatch.test_view_direction
python -B -m unittest airwatch.test_view_aspect
python -B -m unittest airwatch.test_view_lateral_age
python -B -m unittest airwatch.test_view_age_margin
python -B -m unittest airwatch.test_projection_time_information airwatch.test_projection_ideal airwatch.test_projection_age_equivalence
python -B -m unittest airwatch.test_projection_direction airwatch.test_projection_alignment airwatch.test_projection_retiming
python -B -m unittest airwatch.test_projection_geometry
python -B -m unittest airwatch.test_projection_sky_overlap airwatch.test_projection_sky
python -B -m unittest airwatch.test_projection_selection_support airwatch.test_projection_selection airwatch.test_projection_set airwatch.test_paper_tables
~~~
