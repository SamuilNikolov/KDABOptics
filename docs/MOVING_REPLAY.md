# Can the tower keep tracking during a zoom?

**Sometimes.** At the 100 ms deadline the cameras returned **224 of 348** scheduled positions under simulated motion. The original fixed images yielded 268. Median absolute along-runway error was 1.72 m on the 224 estimates, but only one of 36 departure samples survived, and it missed by 52.7 m. A lower median error on different frames does not establish an improvement.

[Position, velocity and type](metrics/moving_optics.csv) · [1 Hz comparisons](metrics/moving_radio.csv) · [Processing costs](metrics/moving_speed.csv) · [Camera calibration](RESECTION.md) · [Real footage](FLIGHT_RESEARCH.md)

## What the camera knows

Each take consists of two separate 16 s Unreal replays of a deterministic path, acquired at up to 30 Hz and 1280 × 720 per view. These are 29 previously studied pairs on 11 paths under five lighting or weather conditions. Coverage is uneven. Ground truth drives the simulator and is reserved for the audit. The detector sees images, timestamps and initial camera calibration. The second camera has an independently known location and initial orientation. The images do not establish those quantities on their own.

- The [harness](../airwatch/moving_replay.py) leaves A fixed and changes B around its optical center. The new combination of sinusoidal motion has upper bounds of 0.195° pan, 0.055° pitch, 0.24° roll and 9.9% change in focal length. This image warp excludes parallax from translation, focus changes, blur and rolling shutter.
- The [stabilizer](../airwatch/stabilized_eye.py) uses the original view at slot zero. Every third exposure it matches the background by skyline or image features. It predicts rotation and focal change for the intervening exposures from two adjacent updates. Missed updates cancel prediction. It maps the central 960 × 540 pixels back into the original sensor coordinates and masks the perimeter, withholding the entire image when that crop is incomplete. This reduces moving edges at the cost of field of view.
- Two independent Guarded 811 detectors now run on the images. The [previous experiment](RESECTION.md#4-recovering-pan-roll-and-zoom-through-a-sequence) reused detections. The tracker tries to lock exclusive pairs from the preceding two seconds until six seconds into a take. For the numerical study we keep the first unique fast candidate after three successive 10 Hz fits at or above 15 m/s. The choice never uses a radio position. An identity reset creates a new track key. A lone type prediction or two agreeing predictions count as a vote.
- The [audit](../airwatch/moving_audit.py) replays the stored optical decisions and checks every position, velocity and type vote against the saved outputs. It then checks whether every supporting detection in both views in the last two seconds was closest to the intended visible aircraft and within half a measured width or eight pixels, whichever is larger. This is a proxy for correct association. No emitted estimate failed that check at the 12 evaluation epochs per take. Two nearby objects or a biased anchor can still fool it.

## Errors and missing estimates

Absolute errors below use the median and 90th percentile against simulation truth each second from 3 to 14 s. Vertical error uses the scene datum. Along means the nominal runway direction. Type accuracy is conditional on a returned location and a current, unambiguous vote. Unknowns are excluded from that denominator.

| Method | Positions / 348 | Along (m) | Vertical (m) | Ground speed (m/s) | Along error >20 m | Correct / votes |
|---|---:|---:|---:|---:|---:|---:|
| Original fixed detections | 268 | 1.87 / 11.06 | 0.23 / 1.00 | 1.17 / 5.38 | 6 | 175 / 196 |
| Moving B, exact epoch | 222 | 1.71 / 10.93 | 0.25 / 0.76 | 1.09 / 3.34 | 2 | 147 / 166 |
| Moving B, 100 ms budget | 224 | 1.72 / 11.18 | 0.25 / 0.77 | 1.10 / 3.64 | 3 | 147 / 166 |

The deadline run retained 218 original positions, lost 50 and gained six. Two previously accurate positions crossed 20 m and one recovered. Of 84 backlit samples, only 39 yielded positions. Just 23 of 35 backlit votes and six of 13 sunset votes were correct. In the cold front, 49 of 96 positions were available and all 37 votes were correct. The mix of flight paths differs by lighting. These counts cannot isolate a weather effect. In particular, a successful DA42 rain clip does not establish reliable recognition in rain.

## Distinguishing an old report from a shift

Each take contributes 256 simulated histories on the same optical observations. There are 7,424 scheduled histories per setting and **4,102 with enough optical and radio samples** at the deadline. No eligible history failed the proximity audit. The remaining 3,322 do not support a two-window decision. Draws are reused across takes with the same aircraft type. These numbers are paired stress tests, not independent flights.

| Timing assumption | False direction on zero shift | Unresolved on zero shift | Correct −40 m | Correct +40 m |
|---|---:|---:|---:|---:|
| Fresh throughout | 48 | 0 | 4,102 | 4,054 |
| Measured position time with jitter | 0 | 233 | 4,102 | 3,869 |
| Hidden late age treated as fresh | 2,099 | 0 | 4,102 | 2,003 |
| Same late age allowed anywhere in 0–800 ms | 2 | 2,762 | 3,033 | 2,003 |

Among 4,102 unshifted controls with the age allowance, 1,338 were confidently inside the band, two were outside and 2,762 were unresolved. Late positions 120 m off in either direction were flagged correctly on all 4,102 eligible histories in all timing settings. On the full schedule that is 55.3%. The measured position time in the second row is hypothetical. Nothing in this study identifies the cause of a real discrepancy.

- Reports are nominally 1 Hz in seconds 2–6 and 10–14. Simulation adds ±8 ms time jitter, a shared camera clock offset up to ±0.5 s rounded onto a 10 Hz query grid, 15% independent loss and correlated 3 m coordinate noise. At least three positions in each window must have optical forward speeds of 8 m/s or higher.
- In the measured-time condition, ages vary independently over 0–800 ms with a shared tag bias of up to ±300 ms and additional jitter up to ±50 ms. The last two rows use identical positions, initially fresh and later delayed by a constant 150–800 ms per history. The [time comparison](AGE_PROVENANCE.md) uses relative timing across windows. It estimates a change in along-runway displacement. A persistent common offset can cancel out.
- Positive means the report is ahead of the camera. A direction requires the entire timing interval to lie at or beyond +20 m or −20 m. An interval strictly between the thresholds is inside. An interval straddling a threshold is unresolved. The interval covers timing assumptions only. It is not a statistical estimate of camera accuracy.
- The track is fixed before computing the residual. A constant shift applied to every late report translates both fitted endpoints by the same amount. The CSV counts an estimate as precise if its interval fits within ±10 m of the injected shift. That count is invariant under this translation. [Allowing reassignment](REPORT_ASSOCIATION.md) would break this equivalence.

## Processing budget

The laptop processed 13,872 common frame pairs out of 13,920 possible. B supplied 13,101 rectified images. The measured mean service rate was 42.78 pairs/s including skipped B images. The median and p95 service times were 21.23 and 37.65 ms. A simulated first-in, first-out queue receiving the measured work at 30 Hz had p95 delay 37.98 ms and no deliveries over 100 ms. The deadline policy uses the latest completed 10 Hz solution up to the requested exposure and projects it at most 250 ms forward. It never carries a label forward or fills an absent input slot.

This measures registration, resampling, parallel detection and association on decoded images. Rendering, decoding, synthetic image motion, model loading, report processing and display are outside the timing budget. The two cameras were rendered on separate passes. This is not a live frame rate or a 4K result. The experiment leaves the live tower unchanged.

## Reproduction

The published table checker uses only the standard library. Recomputing requires the existing research dependencies, private source pairs with detector records and the guarded model files. Run from the repository root. Keep results local, set numerical libraries to one thread and use a fresh destination and CSV prefix. The replay checks for a STOP file in the output directory and any additional directories passed with `--stop-dir`.

```powershell
python -B airwatch/check_moving_replay.py
python -B -m unittest airwatch.test_moving_replay airwatch.test_background_flow airwatch.test_reference_transfer
$root = "Results/PixelPair/pair"
$pairs = Get-ChildItem $root -Directory | Sort-Object Name | Select-Object -ExpandProperty FullName
python -B -m airwatch.moving_replay Results/MotionRun @pairs --mode registered --profile guarded
python -B -m airwatch.moving_audit $root Results/MotionRun Results/replay
```
