# KDAB research tickets

Sprint of 27 December 2026, 18:08:21–21:08:21 UTC. Work is local and offline except for obtaining reusable research material and publishing reviewed project changes.

| Ticket | Priority | State | Work | Acceptance and evidence |
|---|---|---|---|---|
| KD-301 | P0 | Done | Screen first camera responses against shared delay and hidden position age | [Study plan](COHERENCE.md). Compare a physical bound and a learned score on disjoint timing draws. Report false controls and lost shifts in both directions. [Confirmation report](COHERENCE_FINAL.md). |
| KD-302 | P0 | Done | Stress the screen beyond its design limits | [Early stress results](COHERENCE_PILOT.md). Hold out delay recovery, older states and mixed velocity faults. Include paired uncertainty and cases that cannot be resolved. [Confirmation report](COHERENCE_FINAL.md). |
| KD-303 | P1 | Done | Establish a real-video baseline | [Source ledger and replay](FOOTAGE.md). Two clips tested with both tower profiles and no type input. |
| KD-304 | P1 | Done | Score real image detections and type releases | [26 manually scored development samples](FOOTAGE.md#development-clips). Separate unmatched boxes from incorrect labels on the target. |
| KD-305 | P1 | Done | Improve transfer to moving cameras | [Grayscale comparison and additional clips](FOOTAGE.md#independent-checks). Background clutter remains a failure. |
| KD-306 | P0 | Done | Close the sprint | Worker stopped at deadline. Verified 123 paired blocks and 2,080 tests. [Confirmation report](COHERENCE_FINAL.md). |
| KD-307 | P1 | Done | Recover aircraft near trees and suppress background boxes | [Development recheck](FOOTAGE.md#tree-line-follow-up). Recovered 4/9 A330 approach views. Five false proposals remained on 12 negative checks. |
| KD-308 | P1 | Done | Verify open-set behavior | [Image support audit](FOOTAGE.md#suppressing-unsupported-type-labels). Rejected 20 unsupported labels, lost 4/38 plausible labels. Unknown-type rejection on a full aircraft remains unproven. |
| KD-309 | P1 | Done | Preserve small targets during a pan | [Pan compensation](FOOTAGE.md#pan-compensation-for-small-targets). Matched 5/11 Levec views, down to 28 pixels wide. No primary matches on two new C182 taxi clips. |
| KD-310 | P0 | Done | Check whether camera evidence improves screening | [Paired camera audit](COHERENCE.md#supplemental-paired-camera-comparison). Compare fusion against the report score, counting abstentions, uncertainty by timing block and cases with little transverse motion. [Confirmation report](COHERENCE_FINAL.md). |
| KD-311 | P1 | Done | Separate poor localization from unfamiliar aircraft | [Classifier with known boxes](FOOTAGE.md#classifier-with-known-boxes). Strict threshold rejected all 56 samples, including every correct prediction. |
| KD-312 | P0 | Done | Quantify hidden-age ambiguity | [Age allowance sweep](COHERENCE_EXPLORE.md#age-sensitivity). Verified 1,792 exploratory comparisons. A large allowance sharply reduces sensitivity even under ordinary API latency. |
| KD-313 | P1 | Done | Check crop aliasing and scale | [Sampling comparison](FOOTAGE.md#crop-filtering-and-the-motion-channel). Zeroing motion gained seven correct labels but introduced 27 errors on unsupported aircraft for the bundled model. |
| KD-314 | P0 | Done | Separate geometry from speed | [Controlled viewing experiment](GEOMETRY_CONTROL.md). All 720 matched cases had identical evidence for 30 m backward shifts and 0.5 s of extra age. |
| KD-315 | P0 | Done | Check sensitivity outside the training angles | [Feature removal and fallback](GEOMETRY_CONTROL.md#follow-up-after-seeing-the-failure). The switch reduced broadside shared-delay false responses from 84 to 4 but lost 107 backward successes under API delay. |
| KD-316 | P0 | Done | Test independent timing evidence | [Clock comparison](CLOCK_WITNESS.md). At 100 ms noise, broadside stale false responses fell from 118 to 2. Echoing the report clock retained all 118. A hypothetical input only. |
| KD-317 | P1 | Done | Compare controlled motion changes | [Motion controls](MOTION_SEPARATION.md). At eight opportunities, the side-view slowdown reached 70.5% correct across balanced shift and age cases. Straight flight was at chance. |
| KD-318 | P0 | Done | Correct age before candidate generation | [Early correction](CLOCK_PRECHECK.md). At 100 ms clock noise, recovered 85/180 cancelled shifts at a cost of 70 fewer successes across 360 shifts without extra state age. |
| KD-319 | P0 | Done | Audit clock provenance before a rooftop trial | [Offline witness audit](WITNESS_AUDIT.md). Four examples preserve the original camera result while distinguishing repeated, late, missing and jumping timestamps. |
| KD-320 | P1 | Done | Compare pan and static detection in a single pass | [One primary subject](FOOTAGE.md#one-primary-subject-per-frame). Located 16/61, missed 45, produced 21 unmatched boxes and three on 12 negatives. Measured 17.7 samples/s. |
| KD-321 | P0 | Done | Test timing correction with asynchronous changes | [Onset and gap study](CLOCK_OFFSETS.md). A three-second witness outage reduced early correction from 173 to 25 successes in 360 broadside shifts when the age change came first. |
| KD-322 | P0 | Done | Avoid interpreting a missing timestamp as zero age | [Gap policies](CLOCK_GAPS.md). Holding the last age estimate helped under shared delay until the actual age changed. Dropping unstamped reports recovered only 11/2,880 shifted histories. |
| KD-323 | P1 | Done | Distinguish motion from image clutter | [Temporal support](FOOTAGE.md#support-from-earlier-frames). Removed 15 unmatched boxes, lost a small C172 and an A330. Verified 2,455 replayed samples. |
| KD-324 | P0 | Done | Measure the cost of waiting for the second clock | [Bounded waiting](CLOCK_WAIT.md). Linear interpolation gained 70/360 successes for early age changes under shared delay. Later age changes pushed median successful delays over six seconds. |
| KD-325 | P0 | Done | Estimate alert yield at a common latency budget | [Deadline comparison](CLOCK_YIELD.md). Late age changes under shared delay reversed the ranking between five and eight seconds over 720 shifted histories. |
| KD-326 | P1 | Done | Test the support rule on another recording | [Canberra landing](FOOTAGE.md#new-airport-check-at-canberra). All four frozen methods missed 15/15 targets. Unsupported and supported proposals matched their replay contracts. |
| KD-327 | P0 | Done | Verify the full exploratory aggregates before confirmation | [50 timing blocks](COHERENCE_EXPLORE.md). Counts agree across both tables, all size and angle strata and the corresponding physical allowance rules. |
| KD-328 | P0 | Done | Separate first-candidate failures from screening losses | [Disjoint outcomes](COHERENCE_LOSSES.md). Under shared delay, 7,050 forward and 5,149 backward shifts out of 9,000 had no candidate. |
| KD-329 | P0 | Done | Trace the first camera gate | [Instrumented subset](COHERENCE_LOSSES.md#which-check-failed-first). Verified 21,600 histories at both horizons. Shared forward shifts usually failed before the path check. |
| KD-330 | P1 | Done | Compare a generic pretrained aircraft detector | [SSDLite experiment](COCO_AIR.md). Whole-frame RGB located 40/76 with four unmatched boxes and two on negative frames. A single CPU thread was too slow for 30 fps. |
| KD-331 | P0 | Done | Check earlier motion gates at comparable false-control rates | [Calibrated comparison](MOTION_SCREEN.md). Under shared delay, relaxed repeated checks increased paired successes from 659 to 724 of 3,600. Severe-age false releases increased by 19. |
| KD-332 | P1 | Done | Measure CPU acceleration of the generic model | [CPU comparison](COCO_CPU.md). One-thread float RGB means fell from 162 to 52 ms. Two-thread packed RGB averaged 25.9 ms, p95 37.0 ms. |
| KD-333 | P1 | Done | Recover the small targets missed by the generic network | [Motion fallback](COCO_CPU.md#small-aircraft-and-motion-fallback). Supported recovered four C172 anchors and introduced three more unmatched boxes. |
| KD-334 | P1 | Done | Time the full hybrid pipeline | [2,844 samples](HYBRID_REPLAY.md). Processing averaged 81.0 ms. The queue simulation exceeded 250 ms on 52 samples, all in the portrait window recording. |
| KD-335 | P0 | Done | Stress calibration of repeated responses against severe age errors | [Stress calibration](MOTION_STRESS.md). With both severe faults in calibration, none of 2,400 shared-delay small shifts cleared the symmetric screen. |
| KD-336 | P0 | Done | Check direction-specific cutoffs when hidden age clears | [Matched recovery](MOTION_STRESS.md#results). Directional onset calibration released 9 severe-onset controls but 681 on recovery. |
| KD-337 | P1 | Done | Defer expensive motion analysis | [Deferred replay](HYBRID_REPLAY.md#deferred-motion-check). Sparse results agreed, but 604 samples exceeded 250 ms simulated lag despite lower total processing time. |
| KD-338 | P0 | Ready | Prepare a synchronized fixed-camera field check | Verify the camera center, lens model, orientation and frame times. Project archived positions onto calibrated images, compare angular offsets and mark ambiguous or missing timestamps. No live feed. |
| KD-339 | P1 | Done | Show actual real-video classifications alongside source labels | [Optical replay](HYBRID_REPLAY.md#real-video-type-check). Joined 2,844 samples, including one labeled type match on 44 located checks and a visible type error outside the checks. Kept footage, overlays and per-frame outputs local. |
| KD-340 | P0 | Done | Separate missing type matches from classification errors | [Handoff and crop study](HYBRID_REPLAY.md#where-real-video-type-labels-disappear). Only three of 44 located checks had a paired box. Direct crops returned A320neo on seven of 15 Portland checks, with six wrong guesses. |
| KD-341 | P1 | Done | Evaluate causal silhouette voting on the same boxes as the generic detector | [Four new passes](REAL_PASSES.md). Five agreements and 40 withheld on 45 located checks with three crop sizes. Unknown aircraft still require separate evaluation. |
| KD-342 | P0 | Done | Control vertically separated cloud layers and low-angle lighting from the tower | [Tower skies](TOWER_SKIES.md). Eight paired views, repeatable coastal capture, editable layers and an offscreen 30.79 Hz run. Physical realism remains uncalibrated. |
| KD-343 | P1 | Done | Measure releases on unknown aircraft | [Unknown aircraft check](REAL_PASSES.md#unknown-aircraft-check). The three-size vote falsely typed 4/24 matched checks on the A330 and C182. |
| KD-344 | P1 | Ready | Validate the layered sky on site | Collect matched rooftop footage and irradiance or exposure records. Compare horizon contrast, glare, sky texture and aircraft visibility. Test independent winds and terrain shadows. |

## Follow-up on real imagery and cloud rendering

| Ticket | Priority | State | Work | Acceptance and evidence |
|---|---|---|---|---|
| KD-345 | P1 | Done | Move layers independently and project cloud shading | [Sky controls](TOWER_SKIES.md). Verify per-layer wind, restored inheritance, matched images, exposure under rain and live updates. |
| KD-346 | P1 | Done | Test a larger open classifier in poor visibility | [Frozen comparison](WEATHER_TRANSFER.md). Evaluate RGB, grayscale, bounded contrast and a smaller input over the same boxes. |
| KD-347 | P0 | Done | Compare cross-airport fitting and recent agreement | [Cross-airport results](WEATHER_TRANSFER.md). Keep Portland together, measure errors on other aircraft and report silence. |
| KD-348 | P0 | Done | Require a confirming shape estimate | [Silhouette check](WEATHER_TRANSFER.md#check-the-gradient-result-against-the-silhouette). Ten correct, one wrong and 50 withheld in 61 located target-family checks. |
| KD-349 | P0 | Ready | Validate on new rainy and low-sun video | Hold out locations and liveries, report per-pass label accuracy, coverage, delay and other-aircraft false calls. No production replacement before confirmation. |
| KD-350 | P1 | Ready | Sustain 30 updates/s | Measure multiple full replays with frame gaps and end-to-end latency, including six-camera load separately. |

## Camera and clock study, 28–29 December 2026

| Ticket | Priority | State | Work | Acceptance and evidence |
|---|---|---|---|---|
| KD-351 | P0 | Done | Compare a real landing with sparse archived reports | [Optical measurement and clock sensitivity](FLIGHT_RESEARCH.md). Separate calibration from comparison, report unsupported height and preserve the original timestamps. |
| KD-352 | P0 | Done | Measure zoom and yaw sensitivity | [Matched analytic passes](FLIGHT_RESEARCH.md#controlled-camera-sensitivity). Compare a fixed lens assumption with a recorded focal length and show vertical model error. |
| KD-353 | P0 | Active | Identify when clock fitting erases a real displacement | [First 100 blocks](FLIGHT_RESEARCH.md). Continue the bounded study, report verification, yield, both signs, wrong tracks and final block count. |
| KD-354 | P0 | Done | Separate geometry and bad timing | [Per-view geometry replay](STRIP_MOTION.md). Stricter angle and support gates lost many true shifts. Hidden age and slow lateral drift both produced frequent false responses. |
| KD-355 | P0 | Active | Validate an optical height measurement | [Conditional plane fit](STRIP_MOTION.md) measures local up when orientation is known. Recover pitch from independent visual references and recheck against synthetic truth. Withhold unsupported sky altitude on real passes. |
| KD-356 | P1 | Ready | Verify transfer to new footage | Seek independently timed reusable footage and a denser flight record, separate fitting from evaluation, and record negative findings. |
| KD-357 | P0 | Done | Remove dependence on a fixed lateral position | [Two-camera motion replay](PAIR_MOTION.md). A simulated second view 250 m across recovered 86.6% of shifts during slow lateral drift. The same setup recovered just 12.0% with extra hidden report age. |
| KD-358 | P1 | Done | Check wheel-spacing stability under brightness changes | [631 frames from one real pass](FLIGHT_RESEARCH.md#can-brightness-changes-break-the-wheel-measurement). Check hand-labeled centers, shifted regions, exposure sensitivity and abstention. Independent weather validation remains open under KD-349. |
| KD-359 | P0 | Done | Confirm two-camera geometry using independently processed imagery | [Eight paired renders](PIXEL_PAIR.md) with independent optical tracks, weather, clock and pointing stress. Raising B cleared an occlusion in daylight. Guarding against mismatches lost much of the rain coverage. |
| KD-360 | P0 | Done | Check internal archive timing before scoring the camera | [Interval consistency](FLIGHT_RESEARCH.md#can-a-shared-clock-shift-reconcile-the-archive) shows a 6.95 s minimum bound under a 100–200 kt scenario. A common clock adjustment cannot fix the internal disagreement. |
| KD-361 | P0 | Active | Improve paired motion on unseen paths | [Six jet departure pairs](AGE_INTERVAL.md) with frozen estimators, measured ambiguity and abstentions. Elevated B recovered the cold-front takeoff. Backlighting exceeded the 5% fresh-control budget. Independent lateral offsets remain open. |
| KD-362 | P1 | Done | Measure concurrent optical throughput | [Causal paired replay](PIXEL_PAIR.md#two-concurrent-image-streams) reached 46–62 pairs/s from disk. 11 late pairs in a simulated 30 Hz queue. No label carry between frames in the benchmark wrapper. |
| KD-363 | P1 | Ready | Test capture and tracking together | Measure end-to-end timing with both 720p views arriving together under live rendering load. Count dropped, held and stale frames and keep transport timestamps separate from simulation time. |
| KD-364 | P0 | Done | Distinguish silence from evidence about timing | [Age bounds](AGE_INTERVAL.md#timing-sensitivity) eliminated false alerts by leaving all 245 daylight controls unresolved. Independent age measurements remain hypothetical. |
| KD-365 | P1 | Done | Challenge the real footage zoom assumption | [Three wheel groups](FLIGHT_RESEARCH.md#can-wheel-geometry-remove-zoom-error) changed the sign of the trial difference. A small yaw bias quickly dominates the benefit of cancelling focal length. |
| KD-366 | P1 | Done | Validate the upper size veto on independent traffic | [Nine paired passes](TWIN_TRANSFER.md) removed 638 wrong Boeing labels, with little gain within the Diamond family. Stronger confirmation reduced type errors at a large coverage cost. |
| KD-367 | P1 | Done | Test joint motion, focal scale and aspect on a real pass | [Wheel sequence fits](FLIGHT_RESEARCH.md#does-a-better-pixel-fit-mean-better-range) show a lower pixel residual can conceal much larger depth errors. Keep focal calibration independent. |
| KD-368 | P0 | Ready | Validate two-camera track selection on new traffic | Freeze the two-second joint rule. Test new paths, delayed first visibility, crossing tracks and independent camera gaps. Measure failure to acquire, silent substitutions and 1 Hz comparison coverage. |
| KD-369 | P1 | Ready | Validate wing confirmation on unseen lighting | Freeze conflict-only and positive confirmation. Test overcast, low-angle reflections and a new livery on each twin. Count errors, identity switches and abstentions separately. |

## How to use this board

Assign the next unused KD number and give each ticket a measurable acceptance check. Move **Ready** work to **Active** when implementation starts. Use **Blocked** for a specific dependency and **Done** only with linked evidence. A negative experiment can close a research ticket when the measurement and its limitations are reproducible. Keep the original question and preserve completed entries when adding follow-ups.

The [previous study](FORWARD_FINAL.md) found frequent false responses when both timing paths shared a delay. The [camera session audit](IMAGE_SESSION.md) evaluates a single fixed-camera track. Online clips without synchronized, independent position truth are suitable for optical tests only.
