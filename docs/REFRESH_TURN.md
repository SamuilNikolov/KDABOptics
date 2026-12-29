# When a previously good camera calibration goes stale

**Resetting the second camera's clock between passes put the old calibration 15.11 m off in mean 3D position. Refreshing the clock reduced that to 1.71 m on the same 3,540 checks.** When the clock changed during the pass, the first two seconds remained vulnerable. A stale calibration can generate an apparent position discrepancy with no change to the flight path.

[All scenario and time slices](metrics/refresh_turn.csv) · [Update rules](../airwatch/sync_refresh.py) · [Replay](../airwatch/refresh_turn_study.py) · [Initial calibration](TURN_SYNC.md)

## Keep the old calibration or refresh it?

The prior comes from the other four simulated aircraft with shared +20 ms image age and +0.01° yaw bias at camera B. Apply that estimate unchanged, update only the time from the current turn's prefix, or update time every 0.5 s using a rolling window of bearings. The gate uses the four-second update only if the difference from the prior exceeds twice the nominal regression standard error. Every update holds the old yaw fixed.

Entries give mean Euclidean position error in metres among each method's available states. Each scenario schedules 4,800 checks. Use the linked table to compare exactly matched subsets.

| Current rig | Raw | Reuse | Prefix | Rolling 2 s | Rolling 4 s | Gated 4 s |
|---|---:|---:|---:|---:|---:|---:|
| Unchanged | 16.74 | 1.08 | 1.36 | 2.33 | 1.72 | 1.29 |
| Clock reset | 9.14 | 15.11 | 1.37 | 2.33 | 1.71 | 1.71 |
| Yaw reset | 15.23 | 9.09 | 4.04 | 2.57 | 2.14 | 2.14 |
| Yaw reversed | 14.05 | 18.30 | 8.06 | 3.18 | 2.99 | 2.99 |
| Both reset | 0.96 | 16.61 | 3.97 | 2.55 | 2.12 | 2.12 |
| Unchanged, 10% missing pairs | 16.75 | 1.18 | 1.65 | 2.72 | 1.98 | 1.33 |
| Clock reset at first scored exposure | 9.15 | 15.06 | 15.15 | 4.42 | 5.20 | 5.39 |

With a stable rig the gate kept 887 of 960 block decisions on the old calibration. It still made 75 available estimates at least 5 m worse. When yaw reversed, the four-second update reduced mean position error to 2.99 m despite a **20.77 ms mean absolute clock error**. The clock fit can compensate for pointing error. Its output alone cannot diagnose the cause.

## The first seconds after a change

The simulated step resets B from 20 ms old to synchronized at slot 360, without changing yaw. The new exposure samples a later point in the trajectory and the preceding fit history still contains the old offset. No step timestamp is passed to the estimator. The two-second refresh had 122 position errors of at least 20 m in the first two seconds and zero thereafter. The gated four-second rule had 246 in the first two seconds and 22 in the next two. The two-second rule's speed MAE reached 3.99 m/s in the first two seconds, versus 0.71 m/s in the final four.

Over all eight seconds the four-second refresh reduced error from 15.00 to 5.20 m on 3,522 matched states, losing 13 and gaining four. The rolling correction applies a single estimate to all four seconds of optical history. A clock change inside that history can distort the trajectory. These results motivate withholding or rebuilding a track when a clock change is suspected. No live timing rule changed.

## Reproduce and interpret

```powershell
python -B -m airwatch.refresh_turn_study Results/turn-sync.sqlite Results/refresh-turn.sqlite Results/refresh_turn.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_sync_refresh airwatch.test_turn_sync
```

Reuse the [analytical turn inputs](TURN_SYNC.md), including the same angular noise and loss draws. The prior calibration comes from the combined-error case even when the evaluated rig changes. Each rolling update uses only slots strictly before the half-second block start. The prefix ends before the four-second fit history. Invalid updates revert to the prior. The timing gate is a heuristic because neighboring residuals are correlated. Interpolation still requires a buffer of up to two exposures. Earlier outputs are never changed.

The version 1 local archive joins to the parent by turn ID and draw. Settings record the source scenario for each segment. Plans retain each block's applied and proposed timing, fixed yaw, support and failure reason. A repeated prefix plan counts once per block of use. The CSV counts applied decisions under `updates`, gated retentions under `reuse` and invalid fits under `failed`. Raw and unchanged baselines have no update attempts. Compare `paired_m` with `prior_m` for the indicated reference on the same checks. Period labels cover [0,2), [2,4) and [4,8) seconds from the first scored query. The full period overlaps all three.

The archive contains 40,320 block decisions and 201,600 state checks. Arrays follow the parent encoding. Scoring uses the stored float32 truth, which can change the last decimals. Only ten turns from five simulated aircraft underlie these repeats. The input consists of sightlines with correct associations. No camera hardware, image detection or radio message timing is tested here.
