# Exposure timing can dominate real-time availability

With 50 ms to process the image, a 10 ms change in the packet schedule took immediate comparisons from **3,638 to zero** out of 4,320 in a control with perfect nominal clock information. The previous test happened to land exactly on an optical fit tick. Shifting the query by 10 ms required the next tick, which would be captured 90 ms later.

A short projection from a completed state kept at least 3,673 windows available across all ten phases in that control. It also helped with estimated clocks, though timing errors still affected displacement detection.

[All 240 conditions](metrics/packet_phase.csv) · [Processing deadline](OPTICAL_CUTOFF.md) · [Implementation](../airwatch/optical_cutoff.py) · [Study](../airwatch/packet_phase_study.py)

## Variation over a 100 ms camera cycle

The table shows minima and maxima over ten offsets. The optical pipeline allows one pair in flight. Clocks are estimated from [other simulated aircraft](PIXEL_CLOCK.md) except for the known nominal control. Each phase uses the same five underlying passages in three skies, 96 repeated schedules and three windows of four reports per schedule. Count a window with at least two usable comparisons.

| Clock | Release | Projection | Usable / 4,320 | False at 0 m | Correct +25 m |
|---|---:|---|---:|---:|---:|
| Known nominal | 50 ms | No | 0–3,638 | 0–2 | 0–3,398 |
| Known nominal | 50 ms | Yes | 3,673–3,675 | 2 | 3,436–3,448 |
| Estimated | 50 ms | No | 495–1,942 | 9–11 | 494–1,888 |
| Estimated | 50 ms | Yes | 3,551–3,674 | 11 | 3,082–3,130 |
| Estimated | 100 ms | No | 1,304–2,952 | 11 | 1,275–2,705 |
| Estimated | 100 ms | Yes | 3,673–3,679 | 11 | 3,117–3,135 |
| Estimated plus hidden 100 ms | 50 ms | Yes | 3,551–3,674 | 8–12 | 1,982–2,011 |

The no-projection control had zero usable windows at offsets 10 through 70 ms in 10 ms steps. Zero false warnings there carry no information. On a separate recorded two-pair trace, the estimated-clock 50 ms comparison supported 491–1,829 windows directly and 3,545–3,667 with projection.

## What projection costs

In the one-pair estimated-clock 50 ms condition, the phase-specific **mean horizontal position error of projected packets** ranged from 3.23 to 3.52 m against simulated trajectory truth at the requested optical time. Where an unrestricted optical comparison also existed, the mean difference from that later estimate ranged from 0.21 to 0.31 m. These are different references. The first includes original camera error. Neither metric measures hidden packet age. Projection buys time for computation, and cannot establish when the aircraft position was measured.

For each phase from 0 to 90 ms, shift the nominal position epoch, the simulated trajectory sampling time, the optical query and the packet release together. Keep the camera pipeline, noise realizations, age estimates, jitter and packet loss fixed. Use the original [200 ms projection bound](OPTICAL_CUTOFF.md#why-some-frames-are-unavailable) and never skip a failed latest optical fit. Recorded stereo times exclude downstream fit, comparison and display costs. The experiment replays processing deadlines and does not measure live throughput.

## Reproduction

```powershell
python -B -m airwatch.packet_phase_study Results/optical-cutoff.sqlite Results/pixel-clock.sqlite Results/grid-fit.sqlite Results/vectors.sqlite Results/packet-phase.sqlite Results/packet_phase.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_optical_cutoff
```

The v1 archive adds phase in milliseconds to the [prior local schema](OPTICAL_CUTOFF.md#repeat-and-verify). Join the same take and queue to the original timing sequence. Regenerate packets using the passage seed and shift the nominal report epoch by the selected phase. Each paired comparison uses its own unrestricted replay at the same phase. The study verifies exact equality of all 360 zero-phase panels to the original archive. An independent check verified 2,217,603 used report deadlines, resampled window residuals from all 3,600 panels and recalculated all 793,589 projected horizontal errors against trajectory truth. Phases and queue traces reuse the same imagery.
