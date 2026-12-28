# What if the clocks disagree?

**A report age check cannot verify a camera clock.** In the [absolute comparison](PERSISTENT_GAP.md), shifting the indicated report age by −600 ms triggered a time conflict in all 5,120 scheduled short-pair histories. Shifting the camera time by the same amount triggered none. The new conservative rule still gave **1,222 false directions in 2,262 usable histories** in that second experiment. It had no independent evidence of the camera error.

[All 252 conditions](metrics/absolute_clock.csv) · [Offline timing check](../airwatch/absolute_clock.py) · [Experiment](../airwatch/absolute_clock_trials.py) · [Reading a real archive](AGE_PROVENANCE.md#what-the-real-archive-gives-us)

## Measurement contract

Use one clock domain and one associated target per history. The camera supplies exposure time minus the local snapshot time, with a stated error. A separate source can supply the age of the underlying position at that snapshot, again with an error. Add the two time intervals to get the exposure time minus the position epoch. No aircraft position or velocity enters that timing check.

1. Reject duplicate report keys and out-of-order snapshots. Treat a receipt time, unknown source or missing tag as unavailable. Do not reuse an earlier report as another independent measurement.
2. For a position tag, expand its error by any extra receiver offset allowance. If a zero-age initialization might explain the reading, ignore it by default. This sacrifices some genuinely fresh readings.
3. If independently established, a maximum age supplies a fallback range from zero to that maximum. Intersect usable age measurements with this range. Without a maximum, only usable measurements can enter and their minimum age is zero.
4. A single received age interval wholly inconsistent with the physical range invalidates the entire clock history. Return a conflict and withhold the comparison. Without a separate age ceiling a positive stale tag can still be legitimate. The same check can miss a biased reading that stays within range.
5. Use the [two-window estimator](PERSISTENT_GAP.md#compare-the-two-questions). Both windows need three usable reports. The default command requires a signed frame time and an error estimate on every row. It makes no guess for a video lacking that calibration.

## Why withhold the entire history?

A first experiment trusted the external ceiling after a conflict, replacing all readings with 0–800 ms. We then made the actual position 1.4 s old throughout the late window and supplied an accurate age tag. This deliberately violated the assumed ceiling. Trusting the ceiling caused **1,397 false directions** in 2,262 short-pair histories and **2,413** in 4,090 registered histories. Ignoring the ceiling and using the valid age measurements gave zero false directions in both groups. Since we could not tell which source was wrong from a conflict alone, the revised command withholds all of these comparisons. This policy was chosen after seeing the failure, then replayed on the same data.

The table uses the same nominal cameras, repeated paths, noise, packet loss and eligibility rules as the full-pass study. It counts correct directions for separate −40 m and +40 m injections and false directions on the unshifted control. The short pair had 5,120 scheduled histories. In these rows the optional 800 ms ceiling is enabled unless stated otherwise.

| Short pair, conservative policy | Usable | False | Inside | Unresolved | Correct −40 m | Correct +40 m |
|---|---:|---:|---:|---:|---:|---:|
| Nominal timing | 2,262 | 0 | 2,258 | 4 | 2,260 | 2,260 |
| Half of age tags missing at random | 2,262 | 0 | 2,066 | 196 | 2,239 | 2,089 |
| Late tags all report zero | 2,262 | 0 | 1,401 | 861 | 2,169 | 1,488 |
| Late age 1.4 s, accurate tags | 0 | — | — | — | — | — |
| Age bias −200 ms | 353 | 4 | 341 | 8 | 353 | 341 |
| Frame bias −400 ms | 2,262 | 182 | 1,366 | 714 | 2,262 | 1,366 |
| Frame bias −600 ms | 2,262 | 1,222 | 248 | 792 | 2,262 | 248 |

For the zero-fill case, taking the zeros literally yielded 449 false directions on the short pair and 666 on the registered set. Falling back to the independently assumed age limit removed those false directions, leaving 861 and 2,473 unresolved. In the missing-tag case, the uncapped benchmark accepting genuine zero readings retained only 117 and 421 histories. It is unsafe to infer a ceiling from the nominal report frequency.

An inaccurate age source can pass the screen. With +400 ms of age bias on the registered set, just 48 of 4,090 previously eligible histories survived. Fifteen of those 48 still gave false directions. The same +400 ms bias applied to the frame clock left all 4,090 usable and produced 1,349 false directions. No age contradiction occurred in the latter case.

## Reading the experiment

All timing faults are injected into simulated inputs on the same 49 recordings. The nominal frame measurement has a fixed random error within ±20 ms for each history and position tags have independent uniform errors within ±50 ms. The age and frame bias sweeps add the tabulated signed offset throughout the history. The stale case also changes the true time at which the reported point is sampled. No true age enters the decision. All methods use the same cameras and tracks. The frame faults perturb the indicated time without changing the selected images.

| Policy in CSV | Interpretation |
|---|---|
| `literal` | Use any supplied age directly with ±50 ms, otherwise use the age envelope. Reproduces the nominal paired result. |
| `uncapped` | Require an age measurement, accept genuine zero and reject impossible negative ages. No ceiling. |
| `checked` | Check the age against 0–800 ms, accept zero, and trust the ceiling if the source contradicts it. |
| `zero_guard` | Also ignore any reading compatible with a default zero. Still trust the ceiling after conflict. |
| `margin200` | As above with another ±200 ms of receiver uncertainty applied before the age check. |
| `both200` | Also add ±200 ms of frame uncertainty. |
| `withhold` | Reject possible default zeros and withhold every history that conflicts with the ceiling. This is the command's policy when a ceiling is supplied. |

For a nominal short pair the two added 200 ms allowances reduced clear inside decisions to 1,295 and left 967 unresolved. In the −600 ms frame test they still produced 11 false directions. Enlarging the interval is useful only if the allowances have independent support. These widths are sensitivity settings, not recommended field tolerances.

`conflicts_scheduled` counts timing contradictions before optical eligibility. `conflict` counts only those remaining in the supported subset. `fallback` counts supported histories with at least one late comparison using an age envelope. `missed_time` counts histories where at least one used late interval excludes the simulated elapsed time. `false_outside` counts false directions in that subset. `reverse40` counts a wrong direction under either signed injection. `precise` requires the entire unshifted interval to lie within ±10 m. An unavailable history never counts as a successful decision.

## Try the command

Save the illustrative rows as `clock.csv`. The late packet arrival times do not establish position age.

```csv
sample,snapshot_s,report_minus_camera_m,forward_mps,frame_minus_snapshot_s,frame_error_s,age_source,age_s,age_error_s
a,2,-42,70,0,0.02,position_epoch,0.6,0.05
b,3,-42,70,0,0.02,position_epoch,0.6,0.05
c,4,-42,70,0,0.02,position_epoch,0.6,0.05
d,10,-42,70,0,0.02,receipt,0,0
e,11,-42,70,0,0.02,missing,,
f,12,-42,70,0,0.02,unknown,,
```

```powershell
python -B -m airwatch.absolute_clock clock.csv
python -B -m airwatch.absolute_clock clock.csv --max-age-s 0.8
python -B airwatch/check_absolute_clock.py
python -B -m unittest airwatch.test_absolute_clock
```

Without a ceiling the late window is missing and both comparisons are withheld. With the illustrative ceiling the early result is inside and the late result is unresolved. The command also accepts `--offset-s` for extra receiver uncertainty, `--padding-m` for an explicit position allowance and `--allow-zero` for independently verified zero-age semantics. No ceiling is assumed by default. The input already needs calibrated optical positions and velocities. The code cannot derive those from a public clip with unknown zoom and orientation.

For regeneration use the same local `$sets` as [the full-pass study](PERSISTENT_GAP.md#reproduction) with a fresh output file.

```powershell
python -B -m airwatch.absolute_clock_trials Results/timing.csv @sets
```
