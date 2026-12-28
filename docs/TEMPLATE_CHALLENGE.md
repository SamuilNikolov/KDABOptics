# Can we trust a background match?

**A matching skyline cannot verify where the camera is.** In 20 simulated stereo takes, one template from the neighboring camera passed the image registration test. Its five late positions all missed the runway coordinate by over 20 m. A second survey caught it. But when the template and all landmark coordinates used the same wrong origin, even that check passed.

[Image and position audit](metrics/template_optics.csv) · [1 Hz comparisons](metrics/template_radio.csv) · [Independent position test](metrics/mount.csv) · [Separate landmark checks](SURVEY_GATE.md)

## What changed

The [two short-baseline simulated cameras](LIVE_PAIR.md) saw a rolling DA42 in several weather conditions or a C172P at sunset, with repeated conditions across 20 captures. We used an earlier background near 3 s and a second one near 7.5 s. The initial camera calibration was correct during tracking. At the second exposure the test harness rotated B about its optical center by a small rotation vector (−0.146°, +0.047°, −0.132°) in the camera basis and decreased focal length by 4.4%. The static control kept the same view.

The [harness](../airwatch/template_challenge.py) warps the second image and applies the same transformation to B's original optical detections from that exposure forward. It transforms each center, lower anchor and apparent horizontal width and drops out-of-frame anchors. It recomputes association, position and velocity. It does **not** rerun detection or model actual camera translation. The [moving image experiment](MOVING_REPLAY.md) separately tests redetection. The original pixel locations enter the association audit only after fitting. There are 72 supported estimates across the five earlier scoring times per take. The following table counts only later positions at seconds 8–14, out of 140 possible.

| Late input | Background accepted / 20 | Late positions | Over 20 m along error | False directions / usable histories | Cameras passing additional controls |
|---|---:|---:|---:|---:|---:|
| Static | 20 | 108 | 0 | 3 / 2,262 | 20 |
| Correct template, changing view | 20 | 108 | 0 | 3 / 2,262 | 20 |
| Neighbor A supplied as B's earlier image | 1 | 5 | 5 | 159 / 159 | 0 |
| Template center 1 m too far from A | 20 | 76 | 76 | 2,231 / 2,237 | 0 |
| Same center error also in control coordinates | 20 | 76 | 76 | 2,231 / 2,237 | 20 |
| Reference principal point displaced (+6, −4) px | 20 | 80 | 76 | 1,885 / 2,289 | 0 |
| Later survey labels shifted 5 px | 20 | 108 | 0 | 3 / 2,262 | 0 |

The last column applies an additional check on 12 separately generated observations. If rejected, there is no late comparison. The fifth row is the critical exception. Translating both camera and landmarks by the same vector leaves the landmark projections unchanged. B's rays then start from the wrong place relative to camera A. In the last row the bad survey vetoed a good registration. A disagreement alone cannot tell us which source to trust.

Ignoring actual camera movement also failed. With the unmodified calibration after the pan and zoom, all 80 late returns exceeded 20 m and all 2,286 eligible unshifted histories indicated a direction. Using the matching background recovered 108 positions and detected 2,231 backward and 2,183 forward 40 m shifts out of 2,262 usable histories. Each experiment scheduled 5,120 histories, reusing 256 timing draws per capture on two underlying flight paths. The [1 Hz setup](POSE_CONFOUNDS.md) includes measured-age jitter, loss and clock error. There is no evidence of a real radio fault here.

## Independent optical center

The [mount experiment](../airwatch/mount_trials.py) deliberately translates B and every late control point together along the A-to-B baseline when updating the camera. The image registration is the same across trials because a fixed-center orientation fit cannot see this common translation. An independent measurement adds a synthetic error drawn uniformly inside a 3 cm ball. For a reported center, the upper bound is the distance to that measurement plus the declared error radius. A center passes only if that whole bound fits inside the chosen allowance and the control marks also pass. An error radius must bound the full three-dimensional error, including the offset from a survey target to the optical center.

| Shared change at update | False directions / usable with pixel checks only | Accepted / 20 at 10 cm | Accepted / 20 at 25 cm |
|---|---:|---:|---:|
| −1 m | 2,227 / 2,276 | 0 | 0 |
| −20 cm | 263 / 2,269 | 0 | 16 |
| −10 cm | 45 / 2,262 | 0 | 20 |
| −5 cm | 10 / 2,262 | 15 | 20 |
| None | 3 / 2,262 | 20 | 20 |
| +5 cm | 2 / 2,262 | 19 | 20 |
| +10 cm | 4 / 2,262 | 0 | 20 |
| +20 cm | 23 / 2,262 | 0 | 19 |
| +1 m | 2,231 / 2,237 | 0 | 0 |

These are sensitivity settings, not field specifications. The tighter rule rejects some small errors and still allows eight false directions on the −5 cm trials. Zero accepted means no comparison. Giving the repeat measurement the **same** coordinate mistake reproduced the unguarded results at every offset. A copied coordinate is not independent evidence. This experiment assumes an accurate first calibration and changes only one camera during the pass. It cannot bound a persistent, shared error in both cameras.

## Reproduction and field use

Run the standard-library checks with the public tables. Regeneration uses the 20 private simultaneous recordings with calibration images. The final two commands illustrate an offline field check. The [registration](../airwatch/register_frame.py) needs rectified images from a camera whose optical center stays fixed. Supply the separate control CSV in the [survey format](SURVEY_GATE.md#input-files), all rows marked `check`. The JSON mount record has a three-number `enu` array and a nonnegative `radius_m`. Keep that record private. The command cannot establish if the mount measurement was actually independent. Use a new output file and check the exit code. A rejected candidate returns 2 without writing a new camera. No live camera or alert defaults change.

```powershell
python -B airwatch/check_template_challenge.py
python -B airwatch/check_fixed_mount.py
python -B -m unittest airwatch.test_template_challenge airwatch.test_fixed_mount
python -B -m airwatch.template_challenge Results/LivePairs Results/reference
python -B -m airwatch.mount_trials Results/LivePairs Results/centers.csv
python -B -m airwatch.register_frame original.json reference.png current.png candidate.json --method auto
python -B -m airwatch.fixed_mount candidate.json checks.csv mount.json accepted.json --allowance-m 0.10
```
