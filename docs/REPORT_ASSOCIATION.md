# When the nearest aircraft is the wrong one

In one simulated approach, the report moved ahead of the aircraft by 120 m. Rematching by distance attached it to the wrong aircraft in **1,239 of 2,265 late matches** across all 20 takes. Every wrong match occurred in the sunset setup. The other aircraft was taxiing. Its speed kept all 1,239 from reaching a displacement decision. A second fast aircraft can defeat that safeguard.

There is no universal displacement at which identity becomes unknowable. The separation, direction, candidate speeds, missing images and earlier assignments all matter. The tests below use offline 1 Hz radio simulation and either [simultaneous rendered views](LIVE_PAIR.md) or projected points. They do not establish spoofing on the [real landing](FLIGHT_RESEARCH.md). The tower defaults are unchanged.

## Simulated rooftop

Two daylight, two rainy and four backlit takes show the DA42 departing. Twelve sunset takes show the C172P landing. The other trainer taxis. Repeated passes vary settings including exposure and resolution. Each shift has 20 × 256 scheduled histories, with common random draws across takes of the same trajectory. There are just **two primary paths**. Counts measure estimability under replay, not independent flights.

The main comparison assumes a hypothetical position epoch channel with a stable random clock bias up to ±300 ms and independent jitter up to ±50 ms. Each report has a separate age between 0 and 800 ms. Every method opened 3,001 of 5,120 histories, including zero of 1,024 backlit attempts. All opening matches passed the target proximity audit.

| Late shift | Nearest matches | Wrong among matches | Correct directional alerts, nearest | Correct directional alerts, initial ID |
|---:|---:|---:|---:|---:|
| −120 m | 2,527 | 0 | 2,515 | 2,515 |
| +40 m | 2,527 | 0 | 2,428 | 2,428 |
| +60 m | 2,466 | 0 | 2,454 | 2,515 |
| +80 m | 1,819 | 1 | 1,806 | 2,515 |
| +100 m | 1,464 | 377 | 1,075 | 2,515 |
| +120 m | 2,265 | 1,239 | 1,003 | 2,515 |
| +160 m | 2,341 | 1,530 | 810 | 2,515 |
| +200 m | 2,066 | 1,832 | 234 | 2,515 |
| +300 m | 2,495 | 2,316 | 179 | 2,515 |

At +120 m the nearest rule lost 2,119 histories before opening and another 736 before a late majority. Another 23 correct associations lacked sufficient speed support. A 100 m cutoff still admitted 1,214 wrong matches and gave only 317 correct alerts. Requiring a single compatible motion instead yielded 2,312 correct alerts with zero observed wrong matches. This comparison assumes the velocity itself remains reliable.

### Timing cost

With the initial ID held fixed, 2,515 histories met the speed and availability requirements. A directional alert requires a timing interval wholly at or beyond +20 m or −20 m. A clear requires the whole interval inside that band. The remaining finite intervals are unresolved. These bounds account for timing under the assumed model, without covering all image errors.

| Report timing | False alerts at zero | Unresolved at zero | +40 m detected | −40 m detected | Entire interval within 10 m of truth at zero |
|---|---:|---:|---:|---:|---:|
| Fresh | 34 | 0 | 2,488 | 2,508 | 1,586 |
| Jitter with shared calibration | 3 | 105 | 2,428 | 2,494 | 974 |
| Hidden late delay treated as fresh | 1,312 | 0 | 1,203 | 2,515 | 368 |
| Same delay bounded at 0–800 ms | 0 | 1,639 | 1,203 | 2,188 | 2 |

The last two rows reuse identical positions. Each history begins fresh, then adds a fixed unknown 150–800 ms delay. A conservative bound prevented false alerts at the cost of withholding most control decisions. The first two rows use different ages. Fewer alerts with jitter can reflect wider intervals. See [epoch provenance](AGE_PROVENANCE.md) for the estimator.

## Two fast aircraft

We projected centers directly through two 1280 × 720 pinholes with a 14° field, 28.28 m baseline, 30 Hz samples and independent 0.15 px Gaussian noise. The intended aircraft travels at 30 m/s from 1,450 m downrange. The neighbor is 120 m ahead, 12 m across and 14 m above. Three independent optical seeds share the same 256 report histories each. These are deliberately constructed association failures, with supplied 2D tracks and no image detection or wall-clock losses.

- **Parallel.** A +120 m shift made nearest choose the neighbor and declare the displacement inside the band in all 720 of 720 late matches. The locked rule caught all 720. An unambiguous motion requirement withheld all 720. With 65 m lateral separation the motion rule caught all 720.
- **Swapped IDs at 8 s in both cameras.** The locked rule gave 699 false alerts on 699 matches with no shift. With +120 m it gave 699 false clears. Checking motion compatibility on the original ID alone failed identically. Nearest corrected the unshifted case but missed the shifted one.
- **Restart or disappearance.** After a restart at 8 s, no new optical lock could be acquired. With no shift, motion alone attributed 720 reports to the sole remaining neighbor and raised 720 false alerts. A four-second disappearance produced 534 such alerts. The locked rule withheld both cases.
- **Crossing.** The neighbor moves laterally at 7 m/s through the target's course at 12 s. With the vertical gap reduced to 7 m, the intended target failed to open in every trial. An association policy cannot recover missing stereo candidates.

### Following the optical path

Two exploratory [continuation rules](../airwatch/optical_bridge.py) operate on delivered 10 Hz estimates after the 6.5 s opening period, without using reports. Each predicts position from the last half second of fits using a median. The short variant uses the latest fit alone when the gap is at most 250 ms. A continuation needs a unique candidate in both directions within 12 m plus 5 m per second of gap, and within 15 m/s in velocity. After 2.5 s without support the path expires. A prediction never fills a missing output.

Both variants recovered all 699 swapped matches, including the shifted case, and withheld restarts and long disappearances. They cannot resolve an indistinguishable substitution on the predicted path. On the image runs the median rule reduced eligible histories from 2,515 to 1,963. The short variant restored daylight coverage but lost all 396 eligible rainy histories, leaving 2,119 overall. The departure fits showed rapid changes in estimated depth and speed. The short variant was developed after inspecting these cases. Both variants need new data before deployment.

## Protocol and audit

The [stream adapter](../airwatch/association_streams.py) replays both eyes, including the original detector candidates, with the existing stereo acquisition through 6 s and trailing two-second fits. On recorded image runs it uses the measured completion schedule, a 100 ms wait and at most 250 ms extrapolation from an earlier delivered fit. Missing query exposures are unavailable. Some takes first ran group assignment on replay. The recorded completion times exclude any additional offline work.

[Report matching](../airwatch/report_association.py) receives a single stream and all candidate states. Two five-report windows at seconds 2–6 and 10–14 use ±8 ms time jitter, a shared unknown camera offset within ±0.5 s, nearest 10 Hz sampling, independent 15% loss, correlated 3 m coordinate noise and 0.45 m/s velocity noise. The shift changes only late positions along the runway. The report-motion comparison uses horizontal velocity. Each window needs at least three of five votes for one ID.

- Opening selects a unique nearest candidate in 3D within 80 m. A rival within 10 m of the best distance vetoes the vote, including rivals beyond the cutoff.
- Late rules keep the ID, repeat nearest with the same margin and no cap, impose a 100 m cap, require unique compatible motion, or require compatibility on the original ID. Motion uses at least 8 m/s reported horizontal speed, up to 30 m combined cross-course and vertical difference, and up to 12 m/s horizontal velocity mismatch.
- Timing uses only winning samples with at least 8 m/s optical speed along the positive runway axis and three usable samples per window. It compares the change relative to the opening residual. A persistent offset already present at opening is outside this test.
- Only the audit uses simulation labels to check attribution. Every selected fit must have supporting observations closest to the intended center in both eyes and within the larger of half the detection width or 8 px. This proximity proxy can miss overlapping identities. Projection tests use actual source IDs. A changed key can be correct, and an unchanged key can be wrong. Bridge changes count any switch from the opening source on selected samples. The audit checks fits used for scoring, not every intermediate prediction.

## Reproduce

[Image assignments](metrics/live_association.csv) · [Median](metrics/live_bridge.csv) · [Short](metrics/live_short.csv)

[Point assignments](metrics/projected_association.csv) · [Median](metrics/projected_bridge.csv) · [Short](metrics/projected_short.csv)

The first command checks all 5,236 aggregate rows with the Python standard library. Tests and point generation use the project environment. Image regeneration requires the local 20 capture directories. Use new output names for each run.

```powershell
python -B airwatch/check_report_association.py
python -B -m unittest airwatch.test_report_association airwatch.test_optical_bridge
python -B -m airwatch.association_trials Results/points.csv --projection
python -B -m airwatch.association_trials Results/median.csv --projection --bridge
python -B -m airwatch.association_trials Results/short.csv --projection --short
$captures = Get-ChildItem Results/LivePairs -Directory | Sort-Object Name | Select-Object -ExpandProperty FullName
python -B -m airwatch.association_trials Results/images.csv @captures
python -B -m airwatch.association_trials Results/median-images.csv @captures --bridge
python -B -m airwatch.association_trials Results/short-images.csv @captures --short
```
