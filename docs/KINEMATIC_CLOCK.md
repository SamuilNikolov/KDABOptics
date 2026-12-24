# Can a single camera measure a change in report age?

[Analytical paths](metrics/latency936/kinematic128.csv) · [Starting clock offset](metrics/latency936/phase96.csv) · [KDAB replays](metrics/latency936/kdab16.csv) · [Second KDAB split](metrics/latency936/capped16.csv) · [Independent timestamp comparison](WITNESS.md)

A turn gives the camera additional timing information. A velocity sample taken before a turn can point in a different direction from one taken after it. This experiment tries to recover that information without a second receiver, other aircraft or the true event time. On smooth analytical turns it improved distance estimates. Across the mixed KDAB views it also increased false indications. It remains an experimental diagnostic.

## What the models use

Keep at most 12 released 1 Hz position and velocity reports. At each possible split with at least three reports before and two after, consider age changes from −680 to +680 ms every 20 ms. Fit the motion shortfall using the [correlated position and velocity model](GATEWAY.md). A delay increase contributes speed times extra age. Each candidate displacement is the signed motion estimate plus this timing contribution.

* **Bounded** gives equal weight to every clock step in the search interval.
* **Velocity** fits a three-component constant acceleration to the reported velocities evaluated at each proposed set of state times.
* **Kinematic** also fits the trajectory to delivered directions. For each unit ray b the matrix I − bbᵀ projects position onto the plane perpendicular to that ray. Solve for a shared quadratic path, eliminating the unknown starting position. The timing fit uses neither reported position coordinates nor known aircraft dimensions. Reported positions still enter the motion and camera association checks.
* **Phase** allows a pre-existing age as well as a change. The baseline correction is linearized around the acceleration estimated from the velocities at each tested lag. Both baseline and final residual ages are constrained to −120 through +800 ms.
* **Pooled** averages the velocity model's lag hypotheses at the selected split with relative weights exp(−Δcost/2). This changes the point estimate only.
* **Capped** limits the change in the velocity cost from adding camera information to ±4 before scatter adjustment, then applies pooling.

Velocity and projected position error scales in the fit are 0.60 m/s and 1.2 m. They are simulation settings. A profile envelope retains splits and lags within a squared margin of the best score, default 3.75². Direction requires the entire displacement envelope to exclude zero. Explicit image support also requires the signed change in projected residual to exceed 2 m at both retained lag extremes of every retained split. This residual uses the same reports and camera, so the votes are dependent. The results do not identify the cause of a discrepancy.

## First study with controlled motion

The five paths include constant velocity, forward acceleration of 2.5 m/s², lateral acceleration of 1.6 m/s², a circular turn at 40 m/s with a 1 km radius, and a switch from constant speed to acceleration. The latter challenges the smooth-path assumption. At the middle of each 16 s clip the horizontal range is 1,500 m and altitude is 100 m relative to the station. The sightline makes 10° or 85° with travel. Add 0.02° Gaussian component noise to unit bearings and normalize. Fit every third exposure from a single 30 Hz analytical track. This isolates geometry with a uniquely identifiable target.

All cases use [the paired delay, loss and onset simulation](LATENCY_PLAN.md). A timing draw is shared across different paths, views and methods. Each cell below counts estimates within 5 m out of **256** opportunities at ±25 m, with a hidden age increase and explicit image support. A credited decision requires the correct sign and no response on its clean counterpart. A clip contributes at most one decision per method at the 16 s endpoint. An abstention is a miss.

| Path | Velocity, 10° | Kinematic, 10° | Velocity, 85° | Kinematic, 85° |
|---|---:|---:|---:|---:|
| Constant velocity | 13 | 11 | 15 | 15 |
| Forward acceleration | 37 | 31 | 39 | 33 |
| Lateral acceleration | 16 | 39 | 18 | 25 |
| Circular turn | 16 | 39 | 17 | 28 |
| Acceleration transition | 26 | 25 | 29 | 27 |

For the near-radial turn, the median absolute point error across all available fits fell from 8.60 m to 4.26 m. At constant speed the median supported lag span was the entire 1.36 s grid. A numerical best fit then has little meaning. This is consistent with the [exact ambiguity demonstration](GATEWAY_ASYNC.md).

Over all ten view and path combinations with a hidden increase, kinematic image decisions gave 273/2,560 within 5 m and one false control in 1,280. Reducing the margin to 2.58 increased this to 412 and 23 false controls. With independently timed velocities the lower margin gave 102 false controls. On the next 96 timing histories with a recovering cache, the phase variant increased estimates within 5 m from 105 to 153 of 1,920 but still gave 58 false controls in 960. No fixed margin here has a guaranteed error rate.

## Transfer to the KDAB recordings

The next two experiments replay the same 24 synthetic KDAB clips on separate sets of timing draws. Each shift arm acquires and maintains its own camera link, using at most one exposure per 90 ms. The velocity clock does not need images, but the table below always requires explicit image corroboration on the target. Link labels are inspected after the decisions. The table concerns hidden age increases only.

| Timing seeds | Method | False / 384 | Correct sign / 768 | Within 5 m / 768 |
|---|---|---:|---:|---:|
| 710000–710015 | Bounded | 0 | 71 | 1 |
| Same | Velocity | 0 | 76 | 28 |
| Same | Kinematic | 5 | 85 | 29 |
| Same | Phase | 5 | 75 | 21 |
| 720000–720015 | Velocity | 0 | 72 | 21 |
| Same | Pooled | 0 | 72 | 1 |
| Same | Kinematic | 12 | 80 | 24 |
| Same | Capped | 0 | 50 | 3 |

On the second split, pooling reduced median point error over all available velocity fits from 23.76 m to 15.92 m, yet reduced successful camera estimates within 5 m from 21 to one. The median includes unresolved fits. A lower median across all fits does not guarantee better performance on alerts. There is no basis here for replacing the independent timestamp workflow. Preserve the time of each actual position update.

## Replay a normalized stream

```sh
python -m airwatch.epoch_demo --clip diamond --case hidden --export diamond-hidden.jsonl
python -m airwatch.kinematic_stream --id DEMO --events diamond-hidden.jsonl --models velocity kinematic phase pooled capped
python -m airwatch.kinematic_stream --benchmark 10
python -m unittest airwatch.test_kinematic_clock airwatch.test_kinematic_tables
```

Use [the standard normalized event format](EPOCH_RESULTS.md). The CLI defaults to velocity. The per-model `clock` diagnostics use metres for `low`, `high` and `estimate`, seconds for `lag` and `lag_width`. A missing fit means insufficient evidence. A zero `sign` means unresolved direction. `image` requires explicit camera support. The inherited `alert` field remains the original camera comparator's decision. The CLI emits updates at each release, whereas the study scores one endpoint per tape. Do not interpret these endpoint counts as continuous false alarm rates.

On one laptop with one numerical thread, 100 preloaded 16 s streams per model took median / p95 times of 13.51 / 15.35 ms for velocity, 33.85 / 36.24 ms for kinematic, 38.88 / 41.51 ms for phase and 40.15 / 44.10 ms for capped. This excludes imaging, rendering, I/O and waiting for reports. The benchmark alternates execution order after warm-up.

## Reproduce the four campaigns

The first two commands use only analytical paths. The last two need the local Cadence836 recording cache. Use unused output filenames in the [Airwatch environment](RECOGNITION.md).

```sh
python -m airwatch.kinematic_trials kinematic128.csv --first 690000 --count 128 --methods bounded velocity kinematic
python -m airwatch.kinematic_trials phase96.csv --first 700000 --count 96 --methods velocity kinematic phase
python -m airwatch.kinematic_kdab Results/Recognition/weather/Cadence836 kdab16.csv --first 710000 --count 16
python -m airwatch.kinematic_kdab Results/Recognition/weather/Cadence836 capped16.csv --first 720000 --count 16 --models velocity pooled kinematic capped
```

In the KDAB tables use the `all` rows for totals. The other rows partition the same recordings by aircraft, phase or weather. The analytical CSV suffix `_258` denotes the smaller margin. In the kinematic, phase and capped models even the `motion` decision uses camera data to fit the clock. The `image` rule applies the additional signed-residual check.
