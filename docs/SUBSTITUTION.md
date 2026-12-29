# Reacquisition can accept a wrong range

**A five-pixel horizontal shift on replacement detections produced 71 false warnings in 91 windows on the moving rainy approach.** The earlier first-camera check still accepted the replacement. Checking the second camera's earlier observations as well did not reject this case. Leave the recovery method experimental.

[All constructed conditions](metrics/substitution.csv) · [Perturbations](../airwatch/substitution.py) · [Replay](../airwatch/substitution_study.py) · [Unmodified recovery](WITNESS_GATE.md)

## What changed

Start with the [A320neo approach](ACQUISITION_GAPS.md) where one second-camera identifier replaced another. Translate the registered anchor and center of the replacement detections by ±2, 5, 10, 20 or 40 pixels on one image axis at a time. Leave first-camera measurements, original second-camera track, widths and labels unchanged. Recompute stereo association, causal fitting, replacement decisions and simulated radio comparisons from the altered detector outputs. Keep zero offset as a reference and reproduce its stored state exactly.

This is a controlled sensitivity test of localization errors in a plausible alternative detection. No new scene was rendered. It does not measure real identity switches, the frequency of these errors or actual detector noise.

| Horizontal offset | Change accepted | Additional 3D estimates | Mean 3D error on additions | False at 0 m | Usable windows |
|---|---|---:|---:|---:|---:|
| −20 px | Yes | 47 | 54.75 m | 91 | 91 |
| −5 px | Yes | 47 | 8.55 m | 0 | 91 |
| −2 px | Yes | 47 | 4.58 m | 0 | 91 |
| None | Yes | 47 | 8.04 m | 0 | 91 |
| +2 px | Yes | 47 | 13.22 m | 11 | 91 |
| +5 px | Yes | 47 | 22.20 m | 71 | 91 |
| +20 px | Yes | 49 | 64.34 m | 105 | 124 |

These moving-camera results use the earlier first-camera check. The smaller mean error at −2 pixels suggests that the original observations also have bias. Choosing a compensating shift on this same approach would reuse the evaluation target for calibration. Counts vary because changes to detections can change support.

## Can older second-camera bearings help?

Add the median distance between the proposed track projected backward and the last 60 original second-eye matches before the two-second fit. Divide each distance by its original observed width. Require 30 observations spanning at least one second and an observation within ten seconds. Check the same primary-camera criteria in every variant.

| Rule | Moving horizontal shifts accepted / 10 | Moving vertical shifts accepted / 10 | Accepted unmodified track |
|---|---:|---:|---|
| Earlier A only | 10 | 8 | Yes |
| Also B at 20% width | 7 | 6 | Yes |
| Also B at 10% width | 0 | 1 | No |
| Also B at 5% width | 0 | 0 | No |

The fixed control had the same counts of accepted changes. The 20% threshold still allowed the −20 pixel horizontal case with all 91 comparisons falsely warning in the moving replay. Stricter checks lost the real replacement in this simulation. The results motivate testing independent range evidence. All settings reuse one underlying passage and existing simulated report schedules.

## Reproduction

```powershell
python -B -m airwatch.substitution_study Results/witness-gate.sqlite Results/acquisition.sqlite Results/projective.sqlite Results/fixed/manifest.json Results/rotation/manifest.json Results/pixel-clock.sqlite Results/substitution.sqlite Results/substitution.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_substitution
```

The v1 store preserves each take, offset, poll reason, compatible vote count, normalized primary and secondary errors, accepted slot and all optical and report outcomes. Use the [recovery schema](WITNESS_GATE.md#repeat-and-inspect) with `code` replacing `used`. Join on take, offsets and policy for trials. A separate check reconciled the first accepted poll, position errors, support and false-warning counts in all 168 panels covering 48,384 scheduled windows.
