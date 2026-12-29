# Depth calibration after the rainy track change

**All ten alternative reference points worsened 3D accuracy after reacquisition on the moving rainy A320neo.** The unadjusted anchor averaged 8.04 m of position error on the 47 recovered optical states. A learned correction capped at 4 m increased the error to 11.30 m. With a common timing correction, that reduced correct +25 m detections from 26 to six and introduced six false warnings in 91 windows.

[All 66 comparisons](metrics/restored_depth.csv) · [Replay](../airwatch/restored_depth_study.py) · [Earlier acquisition study](WITNESS_GATE.md) · [Calibration models](ANCHOR_DEPTH.md)

## After the same change of identity at 6.5 seconds

All rows use the moving second camera with the same 47 recovered estimates and 91 usable four-report windows of 288. These 91 windows were unavailable with the initial track alone. Every method detected all 91 backward offsets. That directional imbalance is consistent with measurement bias.

| Reference | Mean 3D error | Errors ≥20 m | False at 0 m | Correct +25 m |
|---|---:|---:|---:|---:|
| Unadjusted | 8.04 m | 1 | 0 | 26 |
| Previous 4 m cap | 11.30 m | 1 | 6 | 6 |
| Box center x | 11.98 m | 0 | 10 | 1 |
| Pooled ridge regression | 15.90 m | 7 | 21 | 0 |
| Cold-front mean | 10.75 m | 1 | 3 | 9 |
| Cold-front robust regression | 11.91 m | 1 | 9 | 3 |

The matching fixed trim control showed the same ranking at the top. Its unadjusted anchor gave 7.10 m mean error and 30 forward hits. Cold-front mean, the best alternative by position error, gave 9.88 m and 11 forward hits. The unadjusted anchor is still sensitive to report time. In the moving replay another 100 ms of unreported age led to 14 false warnings and one forward hit. Supplying the known nominal age without the extra delay produced 42 forward hits over 94 available windows.

## Interpretation

This measurement covers one underlying flight, two camera treatments and repeated schedules. None of the recovered observations participated in model training. The same held-out aircraft procedure that helped across the broader sample failed on this difficult segment. An identifier switch does not establish a trustworthy range. Keep post-switch results separate in statistical analyses. The [constructed localization errors](SUBSTITUTION.md) test a further source of false alarms.

## Repeat and audit

```powershell
python -B -m airwatch.restored_depth_study Results/witness-gate.sqlite Results/acquisition.sqlite Results/anchor-depth.sqlite Results/rotating-anchor.sqlite Results/projective.sqlite Results/fixed/manifest.json Results/rotation/manifest.json Results/pixel-clock.sqlite Results/restored-depth.sqlite Results/restored_depth.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_restored_depth
```

Replay the frozen optical selection, apply the first-eye bearing check and freeze its replacement time before trying alternative anchors. Use only the current identity's observations in each two-second causal fit. The new identity's acquisition buffer may contribute to later predictions, with no backfilling. Preserve the original recovery study's fit timing. The unadjusted optical states must reproduce the original results. The v1 archive keeps all 131 six-component states and status flags by take and method, plus packet statuses, residuals and directions in the [original comparison format](WITNESS_GATE.md#repeat-and-inspect). Missing outcomes remain distinct from clean observations. A separate check recomputed recovered errors, support and signed decisions across 19,008 scheduled windows.
