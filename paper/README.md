# IEEE/ION PLANS working manuscript

[Manuscript PDF](manuscript.pdf) · [Outline PDF](outline.pdf) · [Portable LaTeX package](PLANS-LaTeX.zip) · [Research status](../docs/RESEARCH_STATUS.md)

Start with the [one-page outline](outline.pdf). Its table holds the direction of the imposed shift fixed within each column. Each row gives the relevant sample. The [numerical checks](../airwatch/test_paper_tables.py) verify coverage, column order and counts against the public evidence. Secondary comparisons appear in the manuscript. The [paper](main.tex) uses the submitted title and separate LaTeX files for each section. The author block is provisional. The conference portal and personal information are outside this repository.

The [introduction](sections/introduction.tex) asks three questions. How often does a shift produce a new warning? Can a fit to the complete encounter recover the sign of the shift? Can an observer who knows the trajectory distinguish delay from displacement using reported positions alone? The [abstract](sections/abstract.tex) identifies the comparison population for each result. The [checks](../airwatch/test_paper_tables.py) reconcile the [encounter totals](../docs/metrics/projection_encounter.csv) with the [paired signs](../docs/metrics/projection_vector_sign_paired.csv). The [conclusion](sections/conclusion.tex) explains why a warning can coexist with substantial error along the viewing direction. All nine simulated passages [share motion with detector development](../docs/TRAINING_PHASE.md).

The [cutoff plan](../docs/PROJECTION_VECTOR_FIRST_PLAN.md) distinguishes a constant shift from the first report onward from a [change during the encounter](../docs/PROJECTION_ONSET.md). For constant shifts, the three windows end at 6, 10 and 14 s. The step and ramp comparisons use a different decision schedule.

## Verify the published evidence

Section III-E explains how incomplete observations supplied all 480 corrections in the outline. The [numerical checks](../airwatch/test_paper_tables.py) verify the 642 usable turn combinations and the split between three and four contributing aircraft.

The [joint omission check](../docs/PROJECTION_OMIT.md#which-warnings-persisted-under-every-omission) uses the 15,840 original windows once each. Run `python -B -S -m airwatch.projection_omit_all` to recover warning persistence and check that the [joint counts](../docs/metrics/projection_omit_all.csv) expand to the full paired comparison. The optional private replay uses integer time ticks and direct pinhole projection.

The [optical replay of calibration omissions](../docs/PROJECTION_OMIT.md#effect-on-the-optical-comparison) separates warning changes on the full schedule from changes among windows usable on the same reports. Each original window enters four times. Run `python -B -S -m airwatch.projection_omit_windows` to reconstruct the totals from the [transition counts](../docs/metrics/projection_omit_windows.csv).

The [omission check](../docs/PROJECTION_OMIT.md) removes one candidate calibration aircraft at a time after the target is excluded. It separates missing corrections from errors on the remaining comparisons. The public [histogram](../docs/metrics/projection_omit.csv) reproduces the signed and absolute error changes with `python -B -S -m airwatch.projection_omit`.

The [calibration supplement](../docs/PROJECTION_CLOCK_AUDIT.md#from-analytical-stereo-observations-to-480-corrections) traces the analytical stereo observations, quadratic fits, radio errors and available turns behind the age estimates. Run `python -B -S -m airwatch.projection_donor` to reconcile the [stage counts](../docs/metrics/projection_donor.csv). The optional reconstruction also requires the original simulation environment and private archives.

The [optical methods supplement](../docs/OPTICAL_MEASUREMENT.md) gives the channel normalization, search thresholds and regression weights behind Section III-B. The [numerical examples](../airwatch/test_optical_measurement.py) use constructed inputs. A separate check repeats selection on archived detections with their type calls removed.

The [signed distance](../docs/PROJECTION_BEARING.md) in Section IV-D is oriented using the reports. Section IV-E fits a [horizontal vector](../docs/PROJECTION_VECTOR.md) to the distances before that reversal. The [public checks](../airwatch/test_paper_tables.py) reconcile window membership, inferred direction, complete fits and report covariance with the published results. The [direction comparison](../docs/PROJECTION_VECTOR_SIGN.md) distinguishes sign at the end of an encounter from detection at the first warning. Run `python -B -S -m airwatch.projection_vector_sign` to reconstruct the counts.

The [paired sign table](../docs/metrics/projection_vector_sign_paired.csv) retains all 2,971 quiet complete controls. Sections IV-E and V-G restrict the comparison to 498 encounters with a new warning under both shifts. The final estimate had the correct sign in 368 forward and 459 rightward trials. The four joint counts distinguish success under both shifts, one or the other, or neither. No control fit enters either estimate.

Section VI relates these results to the proposed [rooftop protocol](../docs/ROOFTOP_VALIDATION.md). The [timing example](../docs/ROOFTOP_EPOCH.md) derives the interval from age and receipt bounds. The public checks evaluate the limiting 50 ms separation and a shift that exceeds it. All input times in that example are constructed.

From the repository root, run `python -I -S -B paper/verify.py` with Python 3.11 or later. This command uses only the standard library. It checks all six numerical tables, the inputs and geometry of the three figures, the timing comparisons, citation order, internal references and agreement between the LaTeX files and the downloadable archive. Failed or skipped checks give a nonzero exit status.

The checks reconcile published aggregates. They cannot establish optical identity or replay individual decisions from the images and simulated reports. Those steps need the private recordings, detector weights and replay archives. The PDF checks cover file structure and package contents. Rebuilding the document and visually inspecting the typeset pages are separate steps.

The [source check](../airwatch/test_paper_package.py) also verifies that each figure and table is introduced in numerical order before its LaTeX environment. Top-of-column placement can move a table ahead of its first reference. After a rebuild, compare the first reference and caption in reading order. In this draft the first references to Tables I–VI are on pages 3, 3, 3, 5, 5 and 6, with the tables on pages 6, 7, 7, 9, 9 and 10. Figures 1–3 are introduced on pages 3, 3 and 5 and appear on pages 4, 5 and 8.

### Check that the PDF downloads match the source archive

For an offline [page comparison](verify_release.py), run `python -B -S -m paper.verify_release` from the repository root with Tectonic, Poppler's `pdfinfo` and `pdftoppm` on the command path. First populate the TeX cache using the build procedure below. The check uses the local cache only. It verifies the archive file list and source bytes, compiles both entry points from a fresh temporary directory, checks upright US Letter pages and compares each rendered RGB page at 120 dpi against its published counterpart.

On the preparation system, Tectonic 0.17.0 and Poppler 26.11.0 reproduced all eleven manuscript pages and the one-page outline. An earlier revision with the same page counts failed at the first changed page in each document. Differences in the TeX environment can affect layout. A mismatch calls for inspection. Pixel agreement at this resolution does not verify PDF metadata, embedded fonts, conference compliance or the underlying measurements. Inspect the pages visually after each revision.

## Build

Run from the repository root with Python, Matplotlib, and Tectonic. Choose a new output directory each time. The first compilation may download public TeX dependencies.

```powershell
python -B paper/build.py Results/PlansReview
```

Open `outline.pdf` and `main.pdf` in the output directory. The accompanying `PLANS-LaTeX.zip` contains both LaTeX entry points, section files, references and three vector figures. It can be opened as an independent LaTeX project. Select `main.tex` for the paper. To build just the portable package, add `--source-only`. To compile offline after caching TeX resources, use `--cached`.

The eleven-page draft uses US Letter, two columns and the prescribed margins. The [IEEE/ION PLANS preparation instructions](https://www.ion.org/plans/author-resource-center-preparation.cfm) allow up to twelve pages. The author block remains a placeholder. This is a working copy.

Sections III-E, IV-G and V-I describe and evaluate the [report age estimate](../docs/PROJECTION_CLOCK_AUDIT.md). Its calibration uses separate analytical stereo turns of the other aircraft. The target camera selects a track from imagery alone. Of 37,823 matched requests, 37,630 selected an exposure within 25 ms of the request and 10,100 within 25 ms of the position epoch. These repeated comparisons precede window screening. The [public timing summaries](../docs/metrics/projection_clock_audit.csv) distinguish the 480 estimates from their reuse across histories and recordings.

For the proposed rooftop procedure, run the [source review](../docs/ROOFTOP_SOURCES.md) on the generated manifest and register. It compares timestamp meanings before repeating the interval check. The [examples](../airwatch/test_rooftop_sources.py) include a receiver timestamp used as a position epoch, missing age evidence and clock dependencies shared by the camera and receiver.

## Timing comparisons in Sections IV and V

The [timing of contributing pairs](../docs/PROJECTION_EPOCH_SUPPORT.md) in Section V-I describes the original decisions after scoring. Of 37,823 matches, 287 were isolated in windows with no other pair. In 3,195 of 11,102 usable windows, no pair met the 50 ms tolerance against the simulated position epoch. Verify the 40 aggregate rows with `python -B -S -m airwatch.projection_epoch_support`. Section VI-D proposes a separate [field check](../docs/ROOFTOP_EPOCH.md) requiring time bounds derived independently of the observed discrepancy. No field results enter these counts.

| Comparison | Windows | What was held fixed |
|---|---:|---|
| [Frame selection](../docs/PROJECTION_AGE_PAIRS.md) | 11,092 | Every request could vary by up to 25 ms without losing the comparison. The reported counts use the original exposure selection. |
| [Estimated and exact timing](../docs/PROJECTION_TIMING_SELECTION.md) | 10,710 | The same reports contributed at both ages under both timing rules. Frames could change. |
| [Table IV](../docs/PROJECTION_TRUE_TIME.md) | 9,992 | All four unshifted controls were quiet on this subset of the 10,710. The difference in net losses was (241 − 0) − (25 − 16) = 232 warnings, or 2.32 percentage points. |
| [Delay and rearward shift](../docs/PROJECTION_AGE_EQUIVALENCE.md) | 11,102 | The originally selected exposures and reports contributed to both scores. The earlier horizontal coordinates alone changed no decisions. Substituting the earlier height as well changed five. |

The frame test and the comparison of timing rules select their windows separately. The [64 repetitions](../docs/PROJECTION_TRUE_TIME_REPEATS.md) give the variation in the Table IV contrast when the report histories change.

The [timing-only calculation](../docs/PROJECTION_AGE_DECISION.md) in Sections IV-H and V-J compares a 100 ms delay and a rearward shift at a fixed probability of calling a delay a displacement. Run `python -B -S -m airwatch.projection_age_decision` to reconstruct all 30 rows from the [two receipt histograms](../docs/metrics/projection_age_counts.csv). The public checks reproduce the timing-only column in all 60 earlier conditions before testing this decision rule. Table V uses equal prior probabilities and combines positions with the timing measurement. The [manuscript checks](../airwatch/test_projection_age_decision.py) reconcile all six power values with the receipt counts. The assumed 5% rate concerns the two timing hypotheses alone. Section VI-B treats warnings on unshifted controls separately.

Sections IV-H and V-J evaluate the cutoff for independent errors when the entire timing error is shared. The [covariance check](../docs/PROJECTION_AGE_CALIBRATION.md) keeps the timing cutoff calibrated to one common variance fraction and evaluates it under another. Run `python -B -S -m airwatch.projection_age_calibration` for the 90 combinations of horizon, precision and assumed and actual common fractions. Each entry gives the rate under both hypotheses, conditional on receipt and per scheduled sequence.

Sections IV-F and V-B use the [recording counts](../docs/PROJECTION_CONCENTRATION.md) to identify how much of the response came from a few recordings. The checks reconstruct the number needed for half the warnings, keep all ties at that boundary, and compare the selected share of events with its share of eligible windows on the original reports and 64 further draws.

The [paired substitution analysis](../docs/PROJECTION_ANCHOR_GROUPS.md) keeps both recording selections fixed. Panel A of Table II compares unshifted decisions on all 11,102 usable windows. Panel B compares forward decisions on the 10,312 windows quiet at both points. Its 904 measured warnings and the 904 in the separate timing comparison use different eligibility rules. Run `python -B -S -m airwatch.projection_anchor_groups` to separate changes of control eligibility from changes to the forward decision.

Run `python -B -S -m airwatch.projection_balance` to reconstruct [matched and unmatched changes](../docs/PROJECTION_BALANCE.md) behind Table I. The last three columns count comparisons with identical reports and the warnings gained and lost on those comparisons. For the 100 m rightward displacement, only 6,287 windows retained identical contributing reports, even though 7,894 supported a displaced decision.

## Other checks on the numerical results

To verify all six numerical tables directly against the public summaries, run `python -B -S -m unittest airwatch.test_paper_tables`. Table I counts warnings over all 15,840 scheduled windows and over the usable subset. A missing comparison contributes to the first denominator only and has no warning decision. Table II retains the same windows when substituting the simulated reference point. Table III restricts displaced cases to windows with a common quiet control under all three calibrated rules. The [weighting comparison](../docs/PROJECTION_WEIGHT.md) gives the totals on each rule’s own support. The [margin replay](../docs/PROJECTION_WEIGHT_MARGIN.md) applies the proposed timing and alignment allowances. The same test command checks the two-component error and [uncertainty ellipse](../docs/PROJECTION_VECTOR_COVARIANCE.md) results in Section V.

The [common timing interval](../docs/PROJECTION_INTERVAL.md) and [first-response study](../docs/PROJECTION_ONSET_INTERVAL.md) support Sections IV and V. Run `python -B -S -m airwatch.paper_audit` for the [public consistency checks](../docs/PAPER_EVIDENCE.md#verify-the-public-evidence). The timing results use a common offset from −125 to +25 ms throughout a replay. The nominal response count, the number meeting a deadline at every offset, and the number retaining the same first receipt answer different questions.

The [exposure tie study](../docs/PROJECTION_FRAME_TIE.md) verifies the frame selection rule in Sections II and IV. Section V reports the sensitivity to selecting the later exposure on an exact tie. The [midpoint analysis](../docs/PROJECTION_MIDPOINT.md) traces the 13,613 tied requests to 1,491 distinct exposure pairs. The table tests reconcile both counts with the public data. Ties in track selection during the initial two seconds are a separate issue.

The [frame comparison](../docs/PROJECTION_FRAME_SUPPORT.md) in Sections IV-G and V-I follows the original 920 new forward warnings over nested time intervals. At ±1 ms all 523 windows with at least two fixed pairs kept every pair fixed. Of the 397 with no fixed pair, 361 still warned throughout. At ±25 ms none retained two fixed pairs, yet 828 warnings persisted. The [public check](../airwatch/test_projection_frame_support.py) reconciles the text and aggregates with the earlier retiming and tie results.

Sections IV-G and V-I repeat the ±1 ms comparison over a full frame period. The [starting offset analysis](../docs/PROJECTION_FRAME_PHASE.md) explains why 36 losses at zero offset can accompany a mean loss of 3.54 over the interval. Each offset uses its own initial warning set. The public verification command checks the 13 isolated cuts and 12 open intervals, the original event totals, the weighted losses, passage omission ranges and paper text.

The [timing rule comparison](../docs/PROJECTION_CLOCK_RULES.md) in Sections III-E and V-I checks whether the primary directional result depends on the analytical stereo observations used to estimate report age. It holds the target track fixed and compares the rules on common reports and quiet controls. The 500 ms correction uses a known simulation setting. It leaves individual report jitter unresolved.

The [64 repeat simulations](../docs/PROJECTION_REPEATS.md) in Sections IV and V use the original nine passages. The table tests also check the rightward and forward counts, the difference per scheduled window and both sets of repeat statistics. The standard deviations quantify variability from drawing target reports again while retaining the same camera observations and estimated delays.

The [noon and sunset comparison](../docs/PROJECTION_SKY.md) and [recurrence across five renderings](../docs/PROJECTION_SKY_OVERLAP.md) use the original simulated report histories. In Section V-B the five scenes share 3,168 scheduled windows. Of these, 914 matched on reports and exposure times, and 894 also had quiet controls throughout. The retained windows came from three passages. The comparison cannot separate meteorology from lighting, exposure or track selection.

Run `python -B -S -m airwatch.paper_audit --json` to obtain the four entries beginning with `Five scenes` together with the other manuscript checks. The two entries for the directional comparison use the same numerator and show how the interpretation changes with the denominator. The checks run with the Python standard library and require only public summaries.

The [signed discrepancy study](../docs/PROJECTION_DISPLAY_REFERENCE.md) holds the original 756 warning windows fixed for the reference comparison in Section V. The [exposure counts](../docs/metrics/projection_display_overlap.csv) distinguish repeated uses of one optical track from independent recordings. The paper tests check the aggregate intersection between large unshifted estimates and incorrect signs. The [conditional exceedance study](../docs/PROJECTION_DISPLAY_REPEATS.md) uses exact bearings for the distance only. Its warning decisions still use the recorded optical measurements.

The [common threshold bound](../docs/PROJECTION_COMMON_THRESHOLD.md) in Section VI uses the same controls to set and assess a boundary. The [transfer calculation](../docs/PROJECTION_COMMON_TRANSFER.md) uses other simulated reports on the same recordings. The [weighting comparison](../docs/PROJECTION_COMMON_WEIGHT.md) explains the distinction between pooling windows and averaging the nine passage rates.

The [warning unit comparison](../docs/PROJECTION_COMMON_ENCOUNTER.md) uses the same complete encounters for both rates in Section VI. The [encounter calibration](../docs/PROJECTION_PEAK.md) and [recording mix](../docs/PROJECTION_PEAK_MIX.md) are secondary analyses. The [shared clock analysis](../docs/PROJECTION_PEAK_CLOCK.md) tests whether the encounter criterion is met across the timing interval. The fixed primary image threshold remains five.

Run `python -B -S -m unittest airwatch.test_paper_package` to check the published download. The tests compare the archived LaTeX files byte for byte with this checkout, follow the input and figure paths from both entry points, reject extra files and check PDF boundaries. Rebuild and inspect both PDFs after a revision. The package checks alone cannot verify the rendered contents.

The [fixed assignment comparison](../docs/PROJECTION_SELECTION.md) and [track-specific exposures](../docs/PROJECTION_SELECTION_SUPPORT.md) in Sections IV–VI address the 15 unresolved recordings. The table tests compare both rates with their own denominators and check the smallest difference between rightward and forward counts across assignments.

Table IV follows the [same windows across two timing rules and two report ages](../docs/PROJECTION_TRUE_TIME.md). Both rules retain the original measured optical track. The exact simulated epoch changes which exposure is requested. Of 10,710 windows with identical reports, 9,992 had four quiet controls. The 241 losses for 25 m forward under estimated timing split into 68 quiet at both ages, five gains, ten losses and 158 warnings at both ages under exact timing. Run `python -B -S -m unittest airwatch.test_projection_true_time_summary airwatch.test_projection_true_time_joint airwatch.test_paper_tables` to check the published cells, margins and denominators.

Sections IV-G and V-I report the [repeated timing comparison](../docs/PROJECTION_TRUE_TIME_REPEATS.md) separately from the original counts in Table IV. Each repeat first matches the reports in all four conditions and then identifies its own windows with four quiet controls. The repeat mean of 2.25 percentage points describes the difference in changes under added age. The 0.24 points are the standard deviation across 64 target report redraws on the same nine passages. The [11,092-window sensitivity analysis](../docs/PROJECTION_AGE_PAIRS.md) separately requires coverage throughout a ±25 ms range of request times. The supplementary analysis holds each choice of frame fixed across the two report ages. Summing the per-window extrema over all permitted offsets gives forward net reductions of 79 to 373 and rearward increases of 37 to 349. Run `python -B -S -m unittest airwatch.test_projection_true_time_repeats airwatch.test_paper_tables` to check both comparisons.

For the [control selection comparison](../docs/PROJECTION_TIMING_SELECTION.md), Sections V-I and VI-C also retain windows in which an unshifted stream warned. On the original 10,710 matches, adding 100 ms of age reduced total forward warnings by 244 with estimated epochs and 11 with exact epochs. The corresponding reductions in new warnings were 220 and 3. New warnings require a quiet unshifted stream in that condition. Table IV further requires the same windows to be quiet in the other three controls. Across repeats, this last restriction increased the mean difference by 0.36 percentage points using unrounded rates. Run `python -B -S -m unittest airwatch.test_projection_timing_selection airwatch.test_paper_tables` to check the published figures.

Table V compares two possible causes of the same apparent position error. The [age measurement analysis](../docs/PROJECTION_TIME_INFORMATION.md) provides the hypothetical timing data for Eq. (8). Its four- and twelve-report schedules reuse the same 8,744 received positions. The tests verify each entry and the maximum contribution of the positions to the combined result. Run `python -B -m unittest airwatch.test_projection_time_information airwatch.test_projection_age_equivalence airwatch.test_projection_ideal` for the underlying calculations.

## Interpreting the image threshold

The [geometry calculation](../docs/PROJECTION_GEOMETRY.md) uses three exact reference points per recording. A single ideal displacement parallel to the image plane reaches five units when its length equals 0.005 times camera depth. For a general displacement the depth can change and the projected shift follows Eq. (2). The measured window score in Eq. (4) includes the existing residual and averages vectors before taking the norm.

The [public geometric groups](../docs/metrics/projection_geometry.csv) use the same observations in several different partitions. For Section V-B, use only Guarded with a +25 m forward shift and group by ideal scaled shift. Below five, the first two bins contribute 149 + 733 = 882 new warnings in 7,891 + 2,391 = 10,282 quiet windows (8.58%). The remaining bins contribute 38 of 64 (59.38%) from a single passage. Together these groups reproduce 920 of 10,346. The contribution of each group depends on its size, and these descriptive fractions cannot establish a detection range for future flights.

## Interpreting alignment sensitivity

Sections IV-G and V-I report [individual warning persistence](../docs/PROJECTION_ALIGNMENT.md). In the 25 m forward case, 172 of 920 responses persisted for every permitted timing choice and translation of at most one unit. A supplementary comparison uses [one common translation per recording](../docs/PROJECTION_DIRECTION.md). At nominal times, 208 of the 920 forward responses persisted for every direction of a one-unit translation.

A fixed direction per recording preserved at least 420 of the original responses. Including new responses, the minimum count was 456. Each minimum is optimized separately. The analysis holds visibility and tracking fixed and assigns no probability to the offsets. The table tests reconcile these results with the unmodified schedule and the timing-only calculation.

## Recording and report schedules

Sections III–V draw on the [camera layout](../docs/WEATHER_LAYOUT.md), [optical measurement description](../docs/OPTICAL_PROVENANCE.md), [development data audit](../docs/TRAINING_PHASE.md), [first-camera replay](../docs/SINGLE_SCHEDULE.md) and [both tracker summaries](../docs/metrics/report_projection.csv). The public summaries use `guarded` for Guarded and `bundled` for Silhouette. A configuration names a pair of views. The primary comparison uses only the first camera on the shared exposure schedule.

The nine passages each have 96 simulated report histories. Reusing these across the 55 recordings gives 5,280 replays and 15,840 disjoint four-receipt windows per condition. Report histories, camera settings and repeated rendering of the same motion are different levels of replication. The table tests trace the totals and both tracking configurations to the public summaries. Replaying the underlying images requires private data and weights.

## Figure verification

Fig. 1 uses the [two-sided displacement curves](../docs/metrics/projection_thresholds.csv). Fig. 2 illustrates the [signed distance calculation](../airwatch/bearing_figure.py) for straight, level flight. Fig. 3 uses the separate [analytical camera comparison](../docs/metrics/view_geometry.csv). Run `python -B -S -m unittest airwatch.test_projection_figure airwatch.test_bearing_figure` to check the two numerical series and the diagram geometry.

At 39° and 70 m/s in Fig. 2, the perpendicular distance for a 25 m rightward shift decreases from 19.43 to 15.02 m when the report is 100 ms older. For the 25 m leftward shift the magnitude increases to 23.83 m. This example holds course and speed fixed. Section V-L uses the actual simulated motion, position errors and both image coordinates for its [lateral timing comparison](../docs/VIEW_LATERAL_AGE.md). The sign of a horizontal contribution alone does not determine the warning.

Table VI reports [threshold margins](../docs/VIEW_AGE_MARGIN.md) for the oblique view. Each window contributes one shift per sign. The calculation uses the length of the vector change across both replays to bound the absolute change in score. It cannot supply an online tolerance for unknown report age. Horizontal speed and midpoint range were proportional in this design. Run `python -B -m airwatch.view_age_margin` with NumPy to regenerate and check the values.

The [print settings](../airwatch/paper_figure_style.py) select Times New Roman when installed, then Liberation Serif or STIXGeneral. Each vector PDF uses a nominal width of 7.23 inches with labels of 8.15 points or larger. The published figures were checked at the final full text width and in grayscale. The LaTeX archive contains the vector PDFs, so compiling the download does not require the plotting fonts.

To check a local rebuild, run `python -B paper/build.py Results/CheckA --source-only` and repeat in a fresh `Results/CheckB` directory. Compare SHA-256 hashes of the two ZIP files. The archive uses fixed entry dates and permissions and omits figure creation times. Repeated builds matched on the same system. Different fonts, dependencies or compression libraries can change the bytes. Compiled manuscript PDFs are outside this comparison.

## What a new camera comparison would measure

Sections IV-I, V-L and VI-C distinguish two questions. The nine simulated passages compare a rightward and a forward shift in the same recorded view. The [analytical calculation](../docs/VIEW_GEOMETRY.md) holds the forward shift fixed and compares sites on ten different paths. The two percentage point differences use different samples and timing corrections. Subtracting them would have no direct interpretation.

The [paired transitions](../docs/VIEW_DIRECTION.md) in Section V-L compare two separate displacements. In 2,015 of the 2,045 windows that gained a forward warning at the oblique site, the rightward displacement still triggered a warning at both sites. Those counts require both controls to be quiet. The [signed distance](../docs/VIEW_BEARING.md) instead uses all 2,843 usable windows, including control warnings. Its 15.74 m median absolute change came from a purely forward shift, with no added lateral error. The bearing was exact. A single bearing measures displacement normal to the line of sight, which generally differs from displacement normal to the course.

The [planned recordings](../docs/VIEW_PANEL_PLAN.md) use the same ten paths and the fixed 500 ms correction. Each path contributes 96 histories and three windows per history to each site. Each view is scored separately. The primary difference uses all 2,880 scheduled windows per site, including failures to acquire a track. The restricted difference pools only identical contributing reports with two quiet controls. It is undefined on an empty set. Compare the number of paths contributing to each estimate. [No rendered observations on these paths are available yet.](../docs/VIEW_PANEL_STATUS.md)

## Proposed rooftop trial

Section VI-D follows the [field protocol](../docs/ROOFTOP_VALIDATION.md). The limit of one scaled image unit at withheld landmarks and the 25 ms exposure budget are proposed eligibility criteria. Report age requires separate evidence. A failed clock check still permits an optical continuity measurement. An unshifted warning on a real flight cannot be called a false alarm solely because the report was left unchanged.

An independent video review establishes the start of a field encounter. Retain all three scheduled windows of the secondary 1 Hz replay even if track selection or association fails. List radio-only encounters separately. Keep repeated views of one flight together and preserve session boundaries. Offline displacements follow the recorded ground track where available. Simulated displacements use the true horizontal course. An error in the reported track can therefore also change the direction of a field test offset.

Run `python -B -S -m airwatch.rooftop_manifest docs/examples/synthetic_rooftop_v2.json` to check the example. Its twelve bounded pairs also pass the [nearest exposure check](../docs/ROOFTOP_EPOCH.md#does-the-nearest-exposure-stay-the-same) in three scheduled windows. The public verification command tests the [three-report example](../docs/ROOFTOP_EPOCH.md#two-stable-pairs-can-accompany-a-change-in-the-warning) behind Section VI-D. Even with two fixed exposures, changing the third moves the score from 14/3 to 16/3. Passing the [manifest checks](../docs/ROOFTOP_MANIFEST.md) establishes completeness for review only. No rooftop trial results enter the paper.

Section VI-D defines the two denominators for the [paired pilot rehearsal](../docs/ROOFTOP_PAIRED.md). Gains and losses use all three scheduled windows per optical entry. The conditional gain rate uses only matched windows with a quiet original. For the scheduled rates, compare the pooled fraction with the average over flights and separately over sessions. The example uses constructed scores.

Sections II-B and IV-G distinguish the nearest measurement on the track from the nearest recorded frame. Section V-I gives the [results for both rules](../docs/PROJECTION_PICK.md#requiring-the-nearest-recorded-frame). Run `python -B -S -m airwatch.projection_recorded` to check the [27 aggregate transitions](../docs/metrics/projection_recorded.csv). The 240 exclusions removed 47 windows and changed a decision in two of the other 153 affected windows. They concern missing detections, separate from reversing a tie between available measurements.

The [frame choice audit](../docs/PROJECTION_PICK.md) distinguishes a missing track observation from a different frame within tolerance. Of 37,823 matches, 240 used another frame and 23 of those were exact distance ties within the numerical allowance. The counts preserve the original decisions in Table I. Run `python -B -S -m airwatch.projection_pick` to reconcile the public totals.

For the [unavailable controls](../docs/PROJECTION_SUPPORT.md) in Section V-A, [the numerical checks](../airwatch/test_paper_tables.py) verify that 4,320 + 205 + 9 + 204 = 4,738 and that the 11,102 remaining windows agree with Table I. Each window is counted at its first failed step. Section VI-D specifies a separate, prospective timing check for the pilot.

The [indexed pilot rehearsal](../docs/ROOFTOP_TRACK.md) checks the exposure assigned to each declared report. The timing rule is applied to the recording and to the selected track. Frame indices and report membership are checked separately from the warning itself. The test data are synthetic.

The [score rehearsal](../docs/ROOFTOP_SCORE.md) checks Eq. (4) on the frames and updates selected under the proposed protocol in Section VI-D. The version 3 example reproduces the indexed outcomes from pixel coordinates and the focal length. The projections are constructed inputs. The example verifies the arithmetic and report membership only.

The [version 4 rehearsal](../docs/ROOFTOP_PROJECTION.md) calculates both projections from one position, ground track and fixed rectified camera using Eqs. (1) and (2). In this constructed example the matched gain and loss cancel. Two displaced points leave the image, accounting for the difference between the raw and matched counts.

Include the [survey record](../docs/ROOFTOP_PROJECTION.md#checking-the-fixed-pose) to verify the four signed landmark residuals against that camera. Section VI-D specifies the proposed limit of one scaled unit per landmark, equivalent to eight pixels in the example. All scheduled windows remain in the denominator after a failed check. The constructed points provide no estimate of attainable field accuracy.

The proposed field study uses the reported ground track to define the forward and transverse directions. The simulation used known motion. The [direction comparison](../docs/ROOFTOP_PROJECTION.md#comparing-directions) derives both shifts from one position and course. A missing course preserves the original. The example has two matched quiet windows rightward, one forward and one common to both.

Section VI-D uses the [course sensitivity analysis](../docs/PROJECTION_COURSE.md) to relate the true course in Section III to the proposed use of reported course. The [plan](../docs/PROJECTION_COURSE_PLAN.md) fixed nine rotations of both displacement axes. The same 10,346 quiet controls qualified throughout. Of 920 forward gains, 59 persisted at all nine rotations. Run `python -B -S -m airwatch.projection_course` to reconstruct the totals, changes and passage comparisons from aggregate counts.

## Reading the signed timing result

Sections IV-G and V-I compare the two extreme estimates obtained after one omission. The [manuscript](manuscript.pdf) reports net differences among 7,089 windows with the same reports, quiet controls and unequal timing errors. For each window we compared the mean absolute interval from simulated position time to selected exposure across its contributing reports. We made the timing comparison after fixing both sets of decisions. In the [paired results](../docs/PROJECTION_OMIT.md#reversing-the-direction-of-displacement) the closer alternative alone warned in 126 forward and 46 rearward comparisons. The farther alone warned in 89 and 98, respectively. Section VI-C relates these counts to the earlier image requested by a larger correction.

[Passage sensitivity](../docs/PROJECTION_OMIT.md#sensitivity-to-the-mix-of-passages) uses the same reports and fixed corrections. The forward change was positive on six passages, zero on one and negative on two. The rearward change was negative on eight. Pooled differences retained their signs on omitting each passage. Run `python -B -S -m airwatch.projection_omit_mix` to compare weighting schemes.

The two [ways to weight the comparison](../docs/PROJECTION_OMIT.md#which-correction-was-closer-more-often) answer different questions. Omitting any one passage leaves the pooled forward difference positive. Giving equal weight to windows grouped by which age correction was closer changes the forward difference from +0.52 to −0.16 percentage points. The larger correction was closer in 61.05% of the matched quiet subset. This limits the interpretation of the net counts.

Section V-I gives three forward rate differences. Per eligible window the difference was +0.52 percentage points. Averaging the nine passage differences gave +1.15. Averaging the two groups defined by which correction was closer gave −0.16. The last comparison changes the frequency with which each correction is closer. It leaves every paired decision unchanged. Section VI-C uses this result to qualify the pooled increase.

## Interpreting the calibration comparison

Sections IV-G and V-I report the [calibration omissions](../docs/PROJECTION_OMIT.md) at two levels. Compare timing errors only on the 1,848 omissions for which an estimate remained available. The original signed error changes from −10.99 to −14.18 ms when weighted by usable omissions. The latter mean stays fixed after omission because the two middle estimates receive equal weight. Mean absolute error rises by 8.98 ms.

For persistence, count each of the 15,840 scheduled windows once. An original gain must retain the same reports, a quiet control and a warning after displacement for **every** omission. Of the 179 forward gains that failed this test, 56 lost timing support, two changed reports, 17 no longer had a quiet control and 104 lost the displaced warning despite quiet controls. The [numerical checks](../airwatch/test_paper_tables.py) compare the paper and outline with the aggregate evidence. No additional target flights enter either calculation.

The [timing comparison](../docs/PROJECTION_OMIT.md#does-better-timing-imply-more-warnings) examines the 215 windows in which only the larger age correction warned for 25 m forward. It gave a smaller mean absolute difference between exposure and simulated position times in 126 windows and a larger difference in 89. Run `python -B -S -m airwatch.projection_omit_nearest` to check the two definitions of alignment against the joint cells. Both use the frozen track.

[Reversing the shift](../docs/PROJECTION_OMIT.md#reversing-the-direction-of-displacement) reverses the effect of the correction. Among the 9,530 matched quiet windows, 144 rearward decisions differed and all warned only at the smaller correction. Among the 7,089 with distinct mean absolute exposure errors, the closer alignment gave 37 more forward warnings and 52 fewer rearward warnings. These counts reuse the same windows.

[Decomposing the squared score](../docs/PROJECTION_OMIT.md#how-exposure-choice-enters-the-warning-score) distinguishes the change in the control from its interaction with the projected displacement. Among 7,120 common quiet windows with unequal corrections, the larger correction reduced the score in 533 forward tests and increased it in 999 rearward tests. None of these changes crossed the threshold. Run `python -B -S -m airwatch.projection_omit_score` to check the published signs and counts.

The [nested course comparison](../docs/PROJECTION_COURSE.md#how-much-rotation-changes-the-warning-set) uses the same public frequencies to show which gains persisted at smaller rotations. Three of the original forward gains warned at both extremes but failed at an intermediate sample.

In Section VI-D the [continuous rotation comparison](../docs/PROJECTION_COURSE_INTERVAL.md) applies the [projection bound](../docs/PROJECTION_COURSE_INTERVAL_PLAN.md) to Eq. (4). It distinguishes 59 forward gains that persisted at nine angles from 58 that persisted throughout ±10°. The 10,346 original rightward gains held throughout the interval. The public checks reproduce the totals from the frequencies. Verifying every projection requires the original archives.

## Review priorities

1. **Scientific scope.** The simulated perturbation represents an error at the report output. No GNSS radio signals or receiver behavior were simulated. Field validation, dense-traffic identity assignment and fault attribution remain open.
2. **Replication.** The [rendered recordings](../docs/REPORT_PROJECTION.md) share nine passages with the detector development recipe. The [ten additional paths](../docs/VIEW_GEOMETRY.md) have analytical results only. The [anchor substitution](../docs/PROJECTION_ANCHORS.md) preserves the measured schedule. Keep the three experiments distinct.
3. **Comparisons.** The [evidence index](../docs/PAPER_EVIDENCE.md) documents the fixed threshold, control warnings, signed changes, detection delay, missing outcomes and operating-point sensitivity. [Field protocol](../docs/ROOFTOP_VALIDATION.md) describes the measurements still needed.
4. **Submission.** Verify the final byline, affiliations and references with the authors. The build uses a Times-compatible family. Review the [PLANS preparation instructions](https://www.ion.org/plans/author-resource-center-preparation.cfm), applicable publication requirements and PDF compliance before submission. This is a draft.

## References checked for this version

The entries follow first citation order. The package checks compare citation keys, bibliography order, cross-references and DOI links. These checks complement the primary-source review below.

* The [FAA interference guide, version 1.2, Section 3.3](https://www.faa.gov/about/office_org/headquarters_offices/avs/offices/afx/afs/afs400/afs410/GNSS/GPS_GNSS_Interference_Resource_Guide.pdf#page=22) explains how spoofing can affect the position in ADS-B Out. The qualification concerning dependence on GNSS matters because equipment configurations vary.
* [Liu et al.](https://doi.org/10.33012/2024.19749) use a velocity estimate to screen abrupt position changes in the first stage of their method. See Algorithm 1 and Fig. 3 in the [authors' paper](https://web.stanford.edu/group/scpnt/gpslab/pubs/papers/Liu_ION_GNSS_2024_ADSB_Spoof_Detection.pdf). The constant-offset observation in our introduction follows from differencing two positions.
* [Baege et al.](https://doi.org/10.59490/joas.2023.7205) compare reported aircraft locations with reception-time differences at multiple ground stations. The [full article](https://journals.open.tudelft.nl/joas/article/download/7205/5910?inline=1) describes the OpenSky data and sensor selection.
* [Reck et al.](https://doi.org/10.1017/S1759078712000086) compare measured and expected radio arrival directions. We use only the method described in the publisher's abstract. Its performance is not a benchmark for a camera.
* [Patrikar et al.](https://doi.org/10.1038/s41597-025-04775-6) describe the role of report projections in preparing image labels. See the [post-processing and label verification procedure](https://www.joaopadantas.com/files/patrikar2025image.pdf#page=4).
* [Domine et al.](https://doi.org/10.3390/s25030783) evaluate infrared detections against projections of positions derived from ADS-B. See the [evaluation of the camera system](https://www.mdpi.com/1424-8220/25/3/783).
* [Cloete et al.](https://doi.org/10.3390/s26247881) describe calibration on separate days, an estimated 0.3 s lag of their reference relative to their cameras and the selection of the scored sample in [Sections 3.2.4 and 3.2.5](https://www.mdpi.com/1424-8220/26/24/7881). The lag is specific to that study. Our imposed ages and the proposed rooftop timing budget have different meanings.
* [FAA AC 20-165B, Appendix C, Sections C.4.7–8](https://www.faa.gov/documentlibrary/media/advisory_circular/ac_20-165b.pdf#page=97) distinguishes UTC synchronization, position measurement and broadcast. [Appendix D, Sections D.1.12–13](https://www.faa.gov/documentlibrary/media/advisory_circular/ac_20-165b.pdf#page=100) distinguishes GNSS measurement and applicability. [Section D.1.31](https://www.faa.gov/documentlibrary/media/advisory_circular/ac_20-165b.pdf#page=104) defines total latency through transmission. Section II-B of the paper defines the simulated age from trajectory sampling to ground receipt. The imposed rate, age and jitter in Section III-D are experiment settings.
* [Forney, Section 5.2.1](https://ocw.mit.edu/courses/6-451-principles-of-digital-communication-ii-spring-2005/9c669af76ebf74ffe46645541f1ff6b3_chap_5.pdf#page=7) gives the Gaussian pairwise error probability. The [ideal observer comparison](../docs/PROJECTION_IDEAL.md) applies it to the two simulated position sequences after whitening.
