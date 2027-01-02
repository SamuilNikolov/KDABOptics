# Viewing geometry and report age limit single-camera checks of ADS-B position

*Earlier working notes. The [current LaTeX draft](../paper/README.md) includes the anchor substitution and sensitivity to reuse of calibration draws. The results describe a simulated development set. The [evidence index](PAPER_EVIDENCE.md) contains the figure captions, data and reproduction commands.*

## Abstract

A camera can check whether an aircraft lies near the bearing implied by a reported position. Its ability to detect a position discrepancy depends on both viewing geometry and the availability of an independent visual track. We evaluated a fixed, calibrated camera in a simulation of Daytona Beach International Airport using 55 recordings of nine aircraft passages. All nine passages repeated motion present in the detector development data. We displaced simulated 1 Hz Automatic Dependent Surveillance–Broadcast (ADS-B) reports while keeping the optical measurements and report errors fixed. A four-report rule supported 70.1% of scheduled comparisons. It warned in 4.8% of scheduled windows without displacement, 10.3% with a 25 m forward displacement and 70.1% with a 25 m rightward displacement. The sampled course axes lay within 12.4° of the viewing line. At 100 m rightward displacement, all usable windows warned, yet only 49.8% of scheduled windows remained usable. These results motivate reporting directional response together with comparison availability and timing sensitivity. A visual disagreement alone cannot establish the cause of an incorrect position.

## I. Question and prior work

An external observer can compare a reported position with a direction measured from a separate physical signal. For a single fixed camera, a central difficulty is that position errors of equal length need not change image coordinates equally. A second difficulty is that a report and a video frame may describe different times. Both effects matter when a warning is intended to identify an inconsistent position.

Prior work provides useful precedents for optical and ADS-B association. Patrikar et al. project reported positions to assist image annotation and then review the resulting labels manually in TartanAviation [1]. Domine et al. use aircraft reports to calibrate an infrared array and measure its detection performance [2]. The present experiment asks a different question. What happens when the coordinates supplied for comparison are themselves displaced? We freeze optical selection before comparison and vary only the simulated report. This design allows direct counting of warnings introduced, removed or rendered unobservable by the change.

## II. Methods

### A. Optical observations

We used a virtual rooftop viewpoint at the MicaPlex research park near KDAB. Eleven camera configurations crossed with five weather and illumination recipes yielded 55 paired recordings. Each recording covered 16 s at a nominal 30 frames/s. The rendered experiment used local scenery, 1,280 × 720 images and horizontal fields of view from 5° to 9°. We analyzed only camera A. The paired acquisition process can still affect which exposures exist. The original 29 recordings and 26 additional recordings differ in their mixture of conditions [3].

The [paired replay](../airwatch/paired_models.py) ran the Guarded 811 and Silhouette recognition profiles on identical recorded inputs. Both profiles used grayscale intensity and temporal change to propose and track aircraft. The detector regressed the projected aircraft position separately from the box center. A reweighted linear fit over the preceding 220 ms, including the current exposure, gave the [optical anchor](OPTICAL_PROVENANCE.md). The detector learned this target from simulated geometry. Inference used image history, camera calibration and exposure time.

A type prediction did not establish identity. During the first two seconds we counted appearances of each optical track on distinct camera A frames. We accepted the most frequent track only when it had at least 15 detections and a strict lead over the next candidate. The selected track remained fixed. Neither radio coordinates nor simulator labels resolved ties or gaps. The framing targeted one subject per recording, so this test does not establish association accuracy in dense traffic.

A [standalone replay](SINGLE_SCHEDULE.md) using only camera A reproduced every recorded detection output at all 26,247 common exposures for both profiles. Restoring 64 additional camera A exposures increased Guarded coverage from 11,102 to 11,111 usable windows. On the full timeline, 758 unshifted windows warned, compared with 1,627 forward and 11,111 rightward at 25 m. We retained the original schedule for the primary analysis.

### B. Report timing and paired displacement

The U.S. ADS-B Out requirement sets a minimum position and velocity transmission rate of once per second in flight or moving on the surface [4]. Receiver and network delivery can have different timing. We simulated scheduled receipts at seconds 3 through 14. The nominal position epoch was 500 ms before receipt, with uniform jitter of ±50 ms and independent 15% packet loss. Gaussian position errors had marginal standard deviations of 3, 3 and 5 m in east, north and up, with lag-one correlation $0.9^5$ per component [5]. These are experimental assumptions.

The primary time correction came from other simulated aircraft on analytical turns sharing the imposed common delay. The target camera observations came from rendered detections. We also evaluated receipt time alone, the known nominal age with jitter still hidden, and an additional unreported 100 ms of target age. The physical availability of a shared delay estimate remains unverified.

For each passage we reused 96 error and delivery schedules across treatments. We held the observed aircraft motion fixed and changed only reported position by signed offsets of 5, 10, 15, 20, 25, 40, 60 and 100 m along the instantaneous horizontal course or perpendicular to it. Positive values indicate forward or rightward shifts. Only the simulator used the true velocity to create these interventions. Zero displacement retained timing and position errors.

### C. Image comparison

Let $P_i$ denote a reported position in local east, north and up coordinates and $\pi$ the realized rectilinear camera projection in pixels [6]. At receipt $i$, we matched the closest captured anchor $a_i$ within 50 ms of the estimated state epoch, breaking ties toward the earlier frame. We excluded exposures before the optical selection was complete or after receipt. Reports projecting outside the active sensor supplied no residual. With $f$ the focal length in pixels and $I$ the set of valid pairs in a four-report window, the score was

$$
S=\frac{1000}{f}\left\lVert\frac{1}{|I|}
\sum_{i\in I}\left(\pi(P_i)-a_i\right)\right\rVert_2,
\qquad |I|\ge 2.
$$

We issued a warning for $S\ge5$. The score is a scaled tangent-plane difference, approximately milliradians near the principal point. Averaging the vectors allows oppositely signed errors to cancel. Even an accurate report can differ from the estimated optical anchor because of image localization error or a difference in the physical reference point. We retained unsupported windows separately.

### D. Estimands and replication

Three disjoint windows per history yielded $55\times96\times3=15{,}840$ scheduled comparisons per condition. The [primary protocol](PROJECTION_PLAN.md) specifies warnings divided by all scheduled windows. We also report coverage and warnings divided by usable windows. For a matched new warning, the unshifted window must be quiet and the same reports must contribute to both decisions.

The nine simulated passages share five aircraft seeds. Repeated error draws, alternative skies and nearby exposures are dependent. We report sensitivity to giving each passage equal weight and omitting one passage at a time. These ranges describe the panel and do not supply confidence intervals for field performance [7]. The imagery had already been used for development before the projection replay. All nine passages shared simulated motion with the [recorded Guarded proposal training recipe](TRAINING_PHASE.md). At 1,090 of 1,179 reference times, a cached example of the same aircraft lay within 50 ms on its circuit. Holding out seeds for threshold calibration does not test detector generalization to unseen trajectories. The threshold calibration, motion screen and geometry breakdown are secondary analyses.

### E. Matched geometry control

In a [separate analytical experiment](VIEW_GEOMETRY_PLAN.md), we specified ten new motions and two single-camera views of each. Both cameras had the same midpoint range and 16.5° horizontal field. The acute angle between the viewing ray and the horizontal course axis was 5.4–13.6° near the axis and 30.7–49.9° at the oblique site. We substituted exact image positions for optical detections, used identical report histories in each pair and corrected for 500 ms of age. This isolates geometric and timing effects under ideal image availability.

## III. Results

### A. Direction and availability

**Table I.** Guarded 811 with shared timing and the original fixed threshold. New warnings require matching packet inclusion against the control. Fractions use the denominators in their column headers.

| Reported change | Usable / 15,840 | Warned / 15,840 | Warned / usable | New on same reports |
|---|---:|---:|---:|---:|
| Unchanged | 11,102 | 756 (4.8%) | 6.8% | — |
| 25 m forward | 11,102 | 1,625 (10.3%) | 14.6% | 920 |
| 25 m behind | 11,102 | 1,512 (9.5%) | 13.6% | 809 |
| 25 m right | 11,102 | 11,102 (70.1%) | 100% | 10,346 |
| 25 m left | 11,102 | 11,074 (69.9%) | 99.7% | 10,346 |
| 100 m right | 7,894 | 7,894 (49.8%) | 100% | 5,973 |

[Figure 1](PAPER_EVIDENCE.md#figure-1) shows the signed response and coverage curves. Of 4,738 unsupported unshifted windows, 4,320 followed tied optical prefixes. Giving the nine passages equal weight reduced coverage from 70.1% to 63.9%. Unshifted warnings among usable windows rose from 6.8% to 8.7%, with a leave-one-passage-out range of 6.7–10.4%.

In a [retrospective geometry audit](PROJECTION_GEOMETRY.md), the angle between the viewing line and horizontal course axis ranged from 5.16° to 12.39° at the nominal window midpoints. A noiseless forward shift of 25 m projected below five units at 160 of 165 recording-window midpoints. The same rightward shift exceeded five at every midpoint. This calculation used simulator positions only after scoring. It explains a geometric constraint without treating an ideal point as a measured detection.

### B. Timing and onset

An additional hidden 100 ms reduced the number of forward 25 m warnings from 1,625 to 1,380 and raised backward warnings from 1,512 to 1,720. Using receipt time alone yielded 893 and 3,426 respectively, with 1,189 unshifted warnings. An age error can partially cancel a forward displacement or reinforce a backward displacement.

For the [transient replay](PROJECTION_ONSET_PLAN.md) we began with four unshifted reports and then tested sliding four-report windows for eight seconds, requiring support from the newest report. A first incremental warning required a quiet baseline, no earlier or simultaneous control warning, and equal report inclusion at that decision. Of 5,280 histories, 3,523 began with a supported quiet baseline. In the unchanged stream, 427 of those subsequently warned. At four seconds after a 25 m step, 3,375 of all 5,280 histories produced an incremental warning rightward and 268 forward. For a six-second ramp, the corresponding counts were 1,041 and 56 (see the [supplementary onset plot](PAPER_EVIDENCE.md#supplementary-plot-of-onset)). Times refer to simulated receipt and exclude camera delivery and computation.

### C. Calibration and selection

Calibrating a 99th-percentile cutoff on the other four aircraft seeds reduced unshifted warnings to 189. One recording accounted for 188 of these, all involving a retrospective anchor proximity concern. An exploratory opening motion check excluded three tracks, leaving 10,350 usable test windows. On the same remaining observations, applying the check to the training set as well changed rightward 25 m warnings from 2,764 to 9,777 and unshifted warnings from one to 149. Forward warnings increased from two to 569. The [refitting experiment](PROJECTION_REFIT.md) shows that the choice of calibration recordings materially affects the apparent response.

### D. Analytical sensitivity to camera placement

On the ten new paths, a forward 25 m displacement produced a new warning in 163 of 2,880 scheduled windows near the axis and 2,214 of 2,880 in the oblique view. The oblique advantage was 71.2 percentage points and ranged from 68.7 to 74.0 after omitting one flight. Unshifted warnings numbered 82 and 88, respectively. An extra 100 ms of hidden delay reduced forward responses in the oblique view to 1,622, with declines on all ten flights. The [analytical comparison](VIEW_GEOMETRY.md) assumes exact points and does not measure optical performance on new trajectories.

## IV. Discussion and limitations

At 100 m rightward displacement, 3,208 previously usable windows lost support as reports left the camera image. Another 1,607 changed their included reports. The 5,973 new warnings on unchanged reports therefore represent 53.8% of usable controls or 37.7% of all scheduled windows (see the [supplementary availability plot](PAPER_EVIDENCE.md#supplementary-plot-of-availability)). An apparently perfect conditional response can coexist with substantial loss of evidence.

The analytical comparison suggests a practical tradeoff for camera placement. More transverse motion exposes both a forward position error and any difference between image and report epochs. At horizontal speed $v$, an unmodeled age $\delta t$ changes the apparent forward offset $d$ to approximately $d-v\delta t$ over a locally straight segment. A more oblique view cannot distinguish these two contributions without additional timing evidence.

A single direction measurement does not determine metric depth. Errors in pose, exposure time, report age, reference point and association can all produce residuals. The narrow range of course angles in the rendered recordings precludes a general estimate of detector performance for side-on motion. The repeated estimates on these simulations do not establish an operational false-warning rate, a minimum detectable displacement, or attribution to GNSS spoofing or jamming.

The [prospective rooftop protocol](ROOFTOP_VALIDATION.md) reserves independent checks for camera alignment and time transfer, and separates feasibility sessions from subsequent evaluation. Unaltered field reports would support measurement of disagreement. Estimating absolute position error requires an independently timed and surveyed reference. No public recording or field observation enters Table I.

## V. Conclusion

In these simulated approaches and departures, observing a change in bearing was substantially easier than observing a change along the viewing line. Report age and loss of image coverage further changed the response. A useful evaluation should publish the direction of the displacement, how often a comparison was possible and how many new warnings appeared on the same evidence.

## References and supporting methods

1. J. Patrikar et al., “Image, speech, and ADS-B trajectory datasets for terminal airspace operations,” *Scientific Data*, vol. 12, art. 468, 2025. [Original paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC11926361/)
2. L. Domine et al., “Commissioning an All-Sky Infrared Camera Array for Detection of Airborne Objects,” *Sensors*, vol. 25, art. 783, 2025. [Original paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC11820869/)
3. [KDAB capture design and acquisition cohorts](WEATHER_LAYOUT.md) and [matched optical replay](PAIRED_MODELS.md).
4. [14 CFR § 91.227(e), ADS-B latency and transmission requirements](https://www.ecfr.gov/current/title-14/chapter-I/subchapter-F/part-91/subpart-C/section-91.227#p-91.227(e)).
5. [Packet generator and schedules](../airwatch/pixel_clock.py) and [analytical timing transfer](PIXEL_CLOCK.md).
6. [Rectilinear projection implementation](../optics.py) and [OpenCV pinhole geometry](https://github.com/opencv/opencv/blob/4.11.0/modules/calib3d/include/opencv2/calib3d.hpp#L52-L96).
7. A. C. Cameron and D. L. Miller, “A Practitioner’s Guide to Cluster-Robust Inference,” *Journal of Human Resources*, vol. 50, no. 2, 2015. [Author copy](https://cameron.econ.ucdavis.edu/research/Cameron_Miller_JHR_2015.pdf)
