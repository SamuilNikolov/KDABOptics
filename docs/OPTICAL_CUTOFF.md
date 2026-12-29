# What can be compared by the time the packet arrives?

**For packets arriving 50 ms after the nominal position epoch, projecting a recent optical state forward raised usable windows from 1,942 to 3,673 of 4,320.** Correct +25 m warnings rose from 1,888 to 3,119. Both methods gave 11 false warnings at zero displacement. The comparison replays actual detector completion times on the rotating and zooming KDAB imagery.

[All delivery settings](metrics/optical_cutoff.csv) · [Causal matching](../airwatch/optical_cutoff.py) · [Replay](../airwatch/optical_cutoff_study.py) · [Original clocks](PIXEL_CLOCK.md) · [Recorded stereo timings](PACED_STEREO.md)

## Waiting versus projecting

The first table uses a one-pair processing limit, timing from other simulated aircraft and no extra target delay. Each comparison uses the same recorded images and same radio positions. Only packet release and the wait after release change. There are 15 recording conditions, five underlying passages and 96 repeated schedules per passage, with three four-report windows per schedule. Two comparisons are required in each window.

| Nominal release | Additional wait | Allow projection | Usable | False | Correct +25 m | Mean horizontal error at 0 m |
|---|---:|---|---:|---:|---:|---:|
| 50 ms | 0 ms | No | 1,942 | 11 | 1,888 | 4.69 m |
| 50 ms | 50 ms | No | 1,954 | 11 | 1,902 | 4.61 m |
| 50 ms | 100 ms | No | 3,483 | 11 | 3,037 | 4.80 m |
| 50 ms | 0 ms | Yes | 3,673 | 11 | 3,119 | 4.86 m |
| 100 ms | 50 ms | Yes | 3,676 | 11 | 3,137 | 4.85 m |
| 250 ms | 0 ms | No | 3,674 | 11 | 3,140 | 4.85 m |
| 500 ms | 0 ms | No | 3,676 | 11 | 3,138 | 4.85 m |

The 50 ms immediate policy needed 6,045 projected packet comparisons. Two windows became usable and five were lost compared with the [unrestricted replay](PIXEL_CLOCK.md). On the common windows projection returned 3,117 correct forward warnings versus 3,137 unrestricted. The lower mean error without projection is conditional on retaining far fewer observations.

With two pairs in flight at 50 ms and no wait, availability was 1,829 without projection and 3,663 with projection. The two settings use separate timing traces. They describe these recorded runs, without controlling background load.

## Why some frames are unavailable

The time grid is 10 Hz. A 50 ms packet release can require an optical observation at the next 100 ms boundary because the transferred clock offset is imperfect. Moving the deadline to exactly that boundary often still misses processing time. With the exact nominal age supplied and immediate comparison at 50 ms, 3,638 windows were already usable without projection. Uncertainty in timing changes the computation budget.

Fix the [previous position epoch](PIXEL_CLOCK.md#independent-measurements-and-limits) at receipt grid time minus 500 ms, before adding packet jitter or extra target age. Vary the simulated receipt from 50 to 500 ms after that nominal epoch. Keep the estimated comparison epoch fixed. Thus the experiment changes delivery relative to the camera pipeline without refitting or changing timestamps. It does not show the effect of changing the transmission rate.

An interpolated state needs both optical results completed by the deadline. If they are still pending, the projection policy checks the latest completed state at or before the requested time. Extrapolate its velocity for at most 200 ms. Never search past a failed latest state. Missing exposures count as missing only after their scheduled time. No later position or future detector success is used. The stored timing covers the paced stereo pipeline. The later slot-based fit, time transfer, reporting and display add costs outside these measurements. These are replayed deadlines, not a live frame-rate guarantee.

## Repeat and verify

```powershell
python -B -m airwatch.optical_cutoff_study Results/pixel-clock.sqlite Results/grid-fit.sqlite Results/paced-stereo.sqlite Results/optical-cutoff.sqlite Results/optical_cutoff.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_optical_cutoff
```

The local v1 store preserves 30 timing sequences and 3,000 decision panels. Each sequence holds 131 float64 completion times in seconds. Each panel stores uint8 status and int16 last contributing optical tick (96,12), plus float64 window residuals (288,4) and mean direction (288,2). Use the [turn decoder](../airwatch/turn_study.py). A tick of −1 means no comparison. For interpolation the recorded tick is the last endpoint. Packet totals cover all scheduled opportunities and distinguish predictions, pending results and excessive age. Paired columns compare with the [offline reference](PIXEL_CLOCK.md) on the same usable windows. Membership of individual packets can differ. The 500 ms exact-clock controls reproduce every reference window.
