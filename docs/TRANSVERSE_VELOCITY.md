# Checking reported velocity against the camera

**Which motion is observable?** A fixed camera measures the change in sightline. An aircraft flying directly toward the camera can be moving fast while its bearing barely changes. The velocity comparison therefore returns two components, right and up in the local image plane, with the sign **reported minus observed**. A vertical image component includes effects of viewing elevation. Do not interpret it as an independent climb measurement, or the two-component norm as ground speed.

## How the comparison works

1. Use the existing [single-aircraft association](INTEGRITY.md) at the first exposure following each report. Keep the camera rays separate from reported position and velocity. Discard invalid position reports and interrupted links. A history needs at least eight exposures on a common track, with no gap over 150 ms. The optical center must stay within 1 cm of its starting position.
2. Fit a robust quadratic to unit directions over a 0.4, 1 or 2 second window centered on the packet time. Normalize the fitted direction and project its derivative onto the tangent plane. This comparison deliberately waits for half a window and then the next available exposure. Record that delay. This is a fixed-lag estimate and cannot be delivered at the original timestamp.
3. Compare the optical derivative to the angular rate predicted by reported position and ENU velocity. For report direction **u**, slant range **d** and velocity **v**, this prediction is `(v − u(u·v)) / d`. Express both rates in the measured tangent plane. The **reported** option multiplies their difference by **d**. Its units are m/s at the reported distance, so errors in position can affect the result.
4. Separately, the **span** option omits the report range from velocity scaling. It multiplies the optical derivative by the camera's frontal wingspan range estimate and subtracts this from the projection of reported velocity on the observed plane. It still needs position for association. Misclassification or foreshortening can bias span. Missing estimates abstain.
5. Average three consecutive valid same-track signed vectors, then compare the norm to 1, 2 or 4 m/s. A missing estimate clears the corresponding vote history. This is a short average of correlated measurements. The three reports are not independent confirmations.

The [estimator](../airwatch/bearing_rate.py) accepts no trajectory truth or intervention time. The [capture stage](../airwatch/rate_capture.py) produces estimates without velocity labels. A [separate evaluator](../airwatch/rate_trial.py) checks every exposure in each contributing fit and all three fits in each vote against archived synthetic associations.

## Development protocol

The 24 camera recordings from the [cadence study](REPORT_STEPS.md) are reused. No new rendering or image inference is performed. Each clip lasts 16 s with a 5 Hz jittered packet schedule. The first seven seconds are unchanged. A velocity-only change begins at seven seconds and persists for nine seconds. Report position remains on its original noisy path. The study isolates a disagreement in reported velocity, without requiring the reported positions to integrate to that velocity.

The simulated reference is a centered difference over 80 ms. Noisy trials combine the earlier position noise with independent Gaussian velocity noise of 0.25 m/s per ENU axis. Run 12 paired seeds, alternating the sign. Also run the first two seeds without position or velocity noise, retaining the same jittered timestamps. “Clean” applies only to the reports. Camera tracking errors remain. These are simulations and this noise model needs field validation.

| Intervention | Change to reported velocity |
|---|---|
| nominal | No change |
| side1 / side2 / side5 | ±1, 2 or 5 m/s right of the instantaneous sightline |
| climb2 / climb5 | ±2 or 5 m/s along local vertical |
| east3 / north3 | ±3 m/s along one world axis |
| speed10 | ±10 m/s along horizontal travel, keeping climb unchanged |
| course5 | Rotate horizontal velocity ±5° clockwise from north, preserving magnitude |
| radial10 | ±10 m/s along the sightline, a negative control for transverse detectability |
| lag200 | Use velocity from 200 ms earlier without delaying position |

Track course and body heading may differ. The course intervention says nothing about independent yaw, pitch or roll measurements.

## Reading the output

- Every threshold and window length has its own denominator. A noisy row with scope `all` covers 288 windows, a clean one covers 48. Each window includes 45 post-change report opportunities. Do not pool shared exposures as independent flights.
- `verified`, `unverified`, `withheld` and `late` partition those packets. `no_votes` counts windows without a verified three-report vote made entirely from post-change packets. `early` counts windows with a response using only pre-change packets, including those delivered after onset.
- `alerts` counts any post-change response. `verified_first` needs a verified first response, even if its history straddles onset. `confirmed` additionally requires the first above-threshold all-post vote to be verified. The earlier first response can also be the first all-post vote. An unverified first response cannot be repaired by a later retry.
- `paired` counts confirmed windows with an unchanged control free of early and post-change alerts. `quiet_usable` excludes controls with no verified all-post vote. Compare paired responses both to all windows and to quiet usable controls. Response times are measured at availability and only for paired responses.
- Error is the Euclidean distance from the injected velocity **projected onto the true tangent plane**, using verified individual comparisons regardless of alerts. Form the median and p95 within each window. Across windows report quantiles of these statistics separately. `signed_mps` aligns the measured right or up component by the injected sign before aggregation. Reference data enter only the simulator and the downstream audit.

## Measured results on the synthetic camera recordings

The [verified results](metrics/rates_842/summary.csv) cover 72,576 comparisons. The table below uses noisy reports, the 2 m/s threshold and 288 windows per setting. Control responses count windows with a post-change crossing on unchanged reports. Quiet controls exclude both early and later crossings. Paired counts require usable quiet controls and verified first responses. Delay is the median availability time after onset for the first qualifying vote made entirely of post-change measurements in the 5 m/s lateral case.

| Optical window | Scale | Control responses | Quiet controls | Paired lateral 2 m/s | Paired climb 2 m/s | Paired lateral 5 m/s | Delay |
|---|---|---:|---:|---:|---:|---:|---:|
| 0.4 s | Report range | 7 | 276 | 275 | 273 | 276 | 0.67 s |
| 1 s | Report range | 0 | 288 | 288 | 288 | 288 | 0.95 s |
| 2 s | Report range | 0 | 288 | 288 | 288 | 288 | 1.45 s |
| 0.4 s | Visual span | 27 | 257 | 236 | 256 | 257 | 0.67 s |
| 1 s | Visual span | 4 | 284 | 253 | 284 | 284 | 0.95 s |
| 2 s | Visual span | 4 | 284 | 231 | 284 | 284 | 1.45 s |

**For a velocity-only change, start with the one-second fit at report range and a 2 m/s threshold.** The median of per-window median transverse errors on unchanged reports was 0.41 m/s, compared with 0.63 for the shorter fit and 0.35 for the longer one. The two-second fit added half a second to the median response. The one-second span estimate had a median error of 0.57 m/s. Retain it as a separate check when the reported position itself is questionable. The report-range result does not validate the scale it uses.

At the proposed setting a 1 m/s lateral change produced only 38/288 paired responses. Reducing the threshold to 1 m/s raised this to 191/288 but left just 191 usable quiet controls. The full count for 2 m/s changes at the 2 m/s threshold describes whether a vote crossed at least once over nine seconds. Individual estimates fluctuate around the threshold, so the count cannot be read as instantaneous accuracy.

### Why the direction matters

At the one-second report-range setting, a 10 m/s change along horizontal travel yielded 239/288 paired responses, including 19/48 for the A320neo and 72/72 for each Diamond. The median projected change was only 1.22 m/s for the A320neo and 1.88–1.95 m/s for the Diamonds. Aspect and speed differ across passes. A 10 m/s radial change gave **zero** paired responses. The same camera responded to 201/288 eastward and 288/288 northward changes of 3 m/s, and to 288/288 horizontal course changes of 5°. The 200 ms velocity lag produced four paired responses. Timing remains a possible explanation for small differences.

The weather panels share these trajectories and the heavy-rain subset contains only Diamonds. No new aircraft passes or real receiver traffic were collected. Use these results to prioritize further evaluation, without inferring a field detection probability.

## Local replay

With the earlier Cadence836 cache and project Python environment, use a separate output folder. The worker stops between blocks at the supplied deadline and checks receipts before resuming.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m airwatch.rate_campaign "$r/Cadence836" "$r/Rates842" --until $until --repeats 12
python -m airwatch.rate_report "$r/Cadence836" "$r/Rates842"
```

For an archive, add `--publish <new-directory>` to the report command after all 336 blocks complete. The archive includes hashes of the source plan, study code and output.

## When reported position and velocity can both be wrong

Joint849 holds the analysis window at one second and the response threshold at 2 m/s. It crosses seven position conditions with six reported velocity conditions. Each trial uses the same 5 Hz report clock and noise draws as the corresponding Rates842 comparison. Every unshifted position row must reproduce its original velocity result. All 24 recorded synthetic clips are replayed for 12 noise draws. Each comparison uses both reported distance and an apparent-span estimate where available.

Position settings are noisy control, 25 m north, 25 m east, 10 m up, 150 m along the changing sightline, 2 m/s lateral drift and a 200 ms delay. Velocity settings are nominal, 2 or 5 m/s lateral, 2 m/s vertical, 10 m/s along the horizontal direction of travel and a 200 ms delay. Spatial and velocity signs alternate together across report draws. This isolates sensitivity to each channel. The two fields need not describe a physically integrated trajectory.

The optical track is fitted before velocity comparisons or reference checks. Position can affect which observations stay linked. It can also affect how a measured angular rate converts to metres per second. A velocity response on a nominal velocity trial therefore needs scrutiny even if the reported position is displaced.

* `confirmed_on_original_quiet` counts responses where the original nominal position and velocity comparison was usable and quiet.
* `paired` requires a quiet, usable nominal velocity comparison **at the same position perturbation**. Controls with no settled votes cannot qualify.
* `shared_quiet` requires usable votes before and after the position change and both corresponding nominal velocity controls to be quiet. The shared gained and lost columns compare detections on these common trials.
* `error_delta_mps` compares trial median vector errors when both versions have measurements. Changes projected exactly along the sightline can escape the velocity comparison.

```powershell
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m airwatch.joint_campaign "$r/Cadence836" "$r/Rates842" "$r/Joint849" --until $until
python -m airwatch.joint_report "$r/Cadence836" "$r/Rates842" "$r/Joint849" --publish "$r/Joint849Tables"
python -m airwatch.check_joint
```

### How much does a wrong position change the velocity result?

The [24,192 comparisons](metrics/joint_849/summary.csv) show that velocity evidence depends strongly on the distance used to convert angular motion to linear speed. Each cell below covers 288 synthetic replays. The nominal column counts confirmed responses when no velocity change was applied. The last two columns count confirmed responses paired with a usable quiet control at the same position setting.

| Position change | Distance source | Nominal velocity responses | Paired 2 m/s lateral | Paired 10 m/s along travel |
|---|---|---:|---:|---:|
| None | Report | 0 | 288 | 239 |
| 25 m east | Report | 0 | 188 | 228 |
| 25 m north | Report | 24 | 264 | 155 |
| 150 m radial | Report | 59 | 211 | 14 |
| None | Optical span | 4 | 253 | 151 |
| 25 m east | Optical span | 4 | 252 | 135 |
| 25 m north | Optical span | 4 | 240 | 150 |
| 150 m radial | Optical span | 4 | 253 | 151 |

With a 150 m radial shift, the median of trial median velocity errors on unchanged velocity rose from 0.41 to 0.83 m/s using report distance. Span scaling stayed at 0.57 m/s. On 222 common trials where both report-distance controls were quiet and usable, the radial change lost 164 along-travel detections and gained none. A wrongly scaled optical rate can mask a real discrepancy or mimic one. The signs here were coupled, so the loss counts cannot be generalized to arbitrary offset directions. Keep both distance sources visible and treat conflicting velocity conclusions as unresolved.

## Single-target velocity stream

Use the local JSONL adapter separately from the position monitor. It shares the [measurement and arrival time protocol](INTEGRITY.md). Supply a known target ID. The adapter considers other reports during association but only emits rows for the target. For a reproducible example from the cached squall A320neo landing, choose an unused output filename.

```powershell
python -m airwatch.rate_example "$r/Cadence836" example-velocity.jsonl --case side5 --profile prompt
python -m airwatch.rate_stream --events example-velocity.jsonl --id A --hold-ms 250 --window 1 --threshold 2
```

Omit `--events` to read mixed frame, report and tick events from standard input. Report objects contain the position fields `id, t, lon, lat, h` and one velocity representation.

- Use `velocity_enu_mps` for an array of three components in the **fixed KDAB** frame defined by [sitegeo](../sitegeo.py).
- Alternatively supply `ground_speed_mps`, `track_deg` (clockwise from true north, 0 inclusive to 360 exclusive) and `vertical_speed_mps` (positive up). The adapter rotates the local velocity at the reported coordinates into the fixed KDAB basis. Supply compatible vertical measurements. Heading cannot substitute for ground track. Missing components withhold velocity evidence.

Each released target report produces one output object in packet order. The `reported` and `span` fields carry separate evidence states and signed components. `discrepancy` means the three-report norm reached the threshold. `below_threshold` means it did not. Neither status certifies the position or cause. A missing comparison, track change, epoch boundary or packet gap over 1.5 nominal intervals clears voting history. Set `--report-hz` to match the source. Only 5 Hz is used for the development velocity comparison.

Use `decision_s` for consumer timing, including the reorder wait. A null decision time marks an unfinished observation at end of input. `simulated_flush` marks artificial clock advancement when draining the queue after the last arrival. Use periodic ticks to drive deadlines and inspect standard error for dropped events. The consumer limits the number of intervening target reports to 512 without a frame and stops on invalid data.

In this **one synthetic example** the CLI released 469 frames and 80 target packets. Five packets lacked a link and two lacked enough future history. Of the remaining 73, the reported-scale threshold was reached on 43 and the span-scale threshold on 42. The first responses arrived 0.80 s and 1.02 s after onset respectively. They can include pre-change packets in the three-report average. Median rightward estimates after onset were +5.04 and +4.85 m/s for the +5 m/s injection. Repeating with `nominal` and `radial10` triggered no reported-scale responses. A radial change can remain invisible.
