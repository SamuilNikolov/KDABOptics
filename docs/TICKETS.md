# KDAB research tickets

Sprint of 27 December 2026, 18:08:21–21:08:21 UTC. Work is local and offline except for obtaining reusable research material and publishing reviewed project changes.

| Ticket | Priority | State | Work | Acceptance and evidence |
|---|---|---|---|---|
| KD-301 | P0 | Active | Screen first camera responses against shared delay and hidden position age | [Study plan](COHERENCE.md). Compare a physical bound and a learned score on disjoint timing draws. Report false controls and lost shifts in both directions. |
| KD-302 | P0 | Active | Stress the screen beyond its design limits | [Early stress results](COHERENCE_PILOT.md). Hold out delay recovery, older states and mixed velocity faults. Include paired uncertainty and cases that cannot be resolved. |
| KD-303 | P1 | Done | Establish a real-video baseline | [Source ledger and replay](FOOTAGE.md). Two clips tested with both tower profiles and no type input. |
| KD-304 | P1 | Done | Score real image detections and type releases | [26 manually scored development samples](FOOTAGE.md#development-clips). Separate unmatched boxes from incorrect labels on the target. |
| KD-305 | P1 | Done | Improve transfer to moving cameras | [Grayscale comparison and additional clips](FOOTAGE.md#independent-checks). Background clutter remains a failure. |
| KD-306 | P0 | Ready | Close the sprint | Verify reproducibility, regression tests, worker shutdown, publication and an honest report of limitations. |
| KD-307 | P1 | Done | Recover aircraft near trees and suppress background boxes | [Development recheck](FOOTAGE.md#tree-line-follow-up). Recovered 4/9 A330 approach views. Five false proposals remained on 12 negative checks. |
| KD-308 | P1 | Done | Verify open-set behavior | [Image support audit](FOOTAGE.md#suppressing-unsupported-type-labels). Rejected 20 unsupported labels, lost 4/38 plausible labels. Unknown-type rejection on a full aircraft remains unproven. |
| KD-309 | P1 | Done | Preserve small targets during a pan | [Pan compensation](FOOTAGE.md#pan-compensation-for-small-targets). Matched 5/11 Levec views, down to 28 pixels wide. No primary matches on two new C182 taxi clips. |
| KD-310 | P0 | Active | Check whether camera evidence improves screening | [Paired camera audit](COHERENCE.md#supplemental-paired-camera-comparison). Compare fusion against the report score, counting abstentions, uncertainty by timing block and cases with little transverse motion. |
| KD-311 | P1 | Done | Separate poor localization from unfamiliar aircraft | [Classifier with known boxes](FOOTAGE.md#classifier-with-known-boxes). Strict threshold rejected all 56 samples, including every correct prediction. |
| KD-312 | P0 | Active | Quantify hidden-age ambiguity | [Age allowance sweep](COHERENCE.md#hidden-age-sensitivity). Measure false controls and detection of 10–60 m shifts on exploratory timing blocks only. |
| KD-313 | P1 | Done | Check crop aliasing and scale | [Sampling comparison](FOOTAGE.md#crop-filtering-and-the-motion-channel). Zeroing motion gained seven correct labels but introduced 27 errors on unsupported aircraft for the bundled model. |
| KD-314 | P0 | Active | Separate geometry from speed | Hold speed and range constant while varying transverse motion. Determine which timing and position ambiguities survive better viewing geometry. |
| KD-315 | P0 | Active | Check sensitivity outside the training angles | Compare camera feature removal and fallback to the report score, matching the original timing budgets and reporting lost detections. |

## How to use this board

Assign the next unused KD number and give each ticket a measurable acceptance check. Move **Ready** work to **Active** when implementation starts. Use **Blocked** for a specific dependency and **Done** only with linked evidence. A negative experiment can close a research ticket when the measurement and its limitations are reproducible. Keep the original question and preserve completed entries when adding follow-ups.

The [previous study](FORWARD_FINAL.md) found frequent false responses when both timing paths shared a delay. The [camera session audit](IMAGE_SESSION.md) evaluates a single fixed-camera track. Online clips without synchronized, independent position truth are suitable for optical tests only.
