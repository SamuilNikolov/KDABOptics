# Three API updates without a position measurement timestamp

**The camera helped, but old data remained a major source of error.** On 18,000 unshifted histories, a neural network using three API fixes and camera bearings made 75 false calls. Simulating a cache that fell one release behind for 6.5 seconds increased that to **864**. Suppressing duplicate positions still left 665. Exact duplicate removal cannot recover the time of a distinct but stale position.

[All results](metrics/pulse/image_triple.csv) · [Matched comparisons](metrics/pulse/image_triple_pairs.csv) · [Weights and thresholds](metrics/pulse/image_triple.json) · [With an independent position timestamp](IMAGE_GEOMETRY.md)

## Local example

The [cache follow-up](IMAGE_CACHE.md) tests training and calibration against one to three old releases, held positions, changed velocity and missing duplicates.

```powershell
python -m airwatch.image_triple_stream --demo 100 --lag 0.3
python -m airwatch.image_triple_stream --demo 100 --lag 1.8
python -m airwatch.image_triple_stream --demo -100 --lag 0.3
```

The first example estimates +80.35 m for an actual +100 m shift at release 6.6 s. The second misses the same shift after a larger latency change. The third misses a −100 m shift. The aircraft moves at 70 m/s. At 1.8 s the hidden age alone corresponds to 126 m of travel, enough to hide the forward shift. A quiet output is inconclusive.

The CLI accepts [short local camera and API event streams](IMAGE_EPOCH.md) on standard input. Omit the sample field. If supplied, the reader ignores it. Each report freezes its nearest already delivered exposure at the API time, within 67 ms. The reader retains three consecutive fixes and requires two valid links on the same optical track. The first strict score crossing in either direction wins. The score is the excess over a calibrated cutoff. `--cache` selects a synthetic stress test only in verification mode. The reader does not synthesize inputs or drop repeated positions on its own.

## What the optical measurements added

Each row uses the same 18,000 controls plus 18,000 forward and 18,000 backward histories before the added cache challenge. Counts and errors in pairs are **forward / backward**. Supported requires all three associations verified, a correctly signed estimate and actual displacement each beyond 10 m at the first crossing, and silence in the matched control. MAE is the conditional mean absolute displacement error in metres. Counts within 5 m are supported calls out of the full 18,000 per direction.

| Strict rule | False controls | Supported | Within 5 m | MAE (m) |
|---|---:|---:|---:|---:|
| Physical envelope | 11 | 1,762 / 253 | 530 / 0 | 12.81 / 170.82 |
| Motion features | 8 | 337 / 51 | 101 / 12 | 11.39 / 24.33 |
| Last two fixes | 78 | 2,831 / 1,341 | 414 / 152 | 19.45 / 24.09 |
| Three fixes | 75 | 3,167 / 1,601 | 480 / 158 | 18.10 / 24.12 |
| Auxiliary age prediction | 27 | 3,177 / 509 | 567 / 53 | 17.04 / 21.24 |
| Consensus | 47 | 3,405 / 1,099 | 539 / 137 | 17.64 / 23.41 |

All rules use the same visual eligibility check. Compared with the network whose optical features were removed, the three-fix network gained 15.72 / 8.61 percentage points of supported coverage (paired SE 0.30 / 0.37) and triggered on 0.37 percentage points more controls (SE 0.10). Compared with the last two fixes it gained 1.87 / 1.44 points (SE 0.18 / 0.26). The cutoffs are separately calibrated. The comparison does not hold observed false alarms constant.

The three-fix rule issued 3,184 / 1,666 calls. Four / two failed verification or the signed threshold. Additional correct calls also triggered on matched controls. Of 75 false control calls, 70 occurred in the 3.6–4.8 s extra-lag design band. Among shifts in the 10–25 m band, only 42 / 41 of 4,500 were supported. None of those estimates were within 5 m. The auxiliary age loss reduced false alarms by 0.27 percentage points (SE 0.09), but lost 6.07 points of backward support (SE 0.36).

## One more cached release

For releases from 5.0 s inclusive to 11.5 s exclusive, substitute the preceding released position while keeping the current API timestamp and release time. Copy the source position's true displacement and measurement time for evaluation. The paired version also substitutes the earlier velocity. The other version keeps the current velocity. Both use the original preceding report, avoiding recursive freezing. A missing preceding report leaves the current release intact.

| Cache condition | Three-fix false calls | Three-fix incorrect forward / backward | Auxiliary false calls |
|---|---:|---:|---:|
| Original timing | 75 | 4 / 2 | 27 |
| Stale position and velocity | 864 | 468 / 383 | 263 |
| Same after duplicate removal | 665 | 281 / 197 | 210 |
| Stale position only | 828 | 410 / 325 | 266 |
| Same after duplicate removal | 677 | 272 / 197 | 237 |

The paired cache increased the false-call rate by 4.38 percentage points (paired SE 0.20). With duplicate removal the increase over original was 3.28 points (SE 0.15). The filter removed 17,997 of 224,656 releases by exact equality of consecutive position vectors. It checked that every arm had the same duplicate schedule. No model was retrained for this challenge. The excess false calls rule out treating this detector as a live default.

## Training and evaluation

- Use the [geometry study](IMAGE_GEOMETRY.md) fit, calibration and repeat archives, with 40, 64 and 200 seeds respectively. The repeat panel reuses ten evaluation clips and timing histories. The evaluation represents simulation variability within these clips. The 1 Hz API includes original packet loss, jitter, queues, changing velocity bias, timing differences between velocity and position and nine lag and shift scenarios. The added cache challenge changes the observation history. It cannot establish how often a real provider returns stale positions.
- The physical baseline compares apparent optical and motion offsets expressed in seconds of travel, allowing 4.8 s more age for backward evidence. Its point is the mean of the uncorrected motion residual and nominally centered optical estimate in the selected direction. This poor backward estimate is a diagnostic.
- Four 32-unit networks use the same initialization, shuffle and three-fix eligibility. The full input has four bearing-derived quantities at each of three reports and ten motion quantities on each interval. Time enters through differences and causal association. The last-two model drops the earliest bearing and earlier motion block. The motion model drops all 12 optical inputs. The auxiliary network adds a training loss for predicting position age from the same measurements. Only its training targets use the simulated age. No network receives identifiers, absolute position, measurement time, true age or true displacement as features.
- Fit a three-class loss and two direction-specific magnitude regressions for 22 epochs. The 118,919 eligible examples include 76,594 neutral or unverified, 21,961 forward and 20,364 backward cases. Consensus takes the weaker of the full and auxiliary scores and averages their estimates. Calibrate separately on each direction's maximum score per control episode, splitting the nominal 0.1% or 0.5% tail budget equally. These targets do not guarantee a held-out rate. Use ten blocks of 20 seeds for paired SEs. Same-release MAE comparisons require support in both methods on the same release. In cache versus original comparisons the payload can differ at that release.
- All input and output is local. No live feed or real aircraft interference is involved. The detector cannot establish the cause of a mismatch.

## Rebuild

Start from the [existing synthetic tapes](IMAGE_GEOMETRY.md). Choose fresh paths for generated files.

```powershell
$d = "Results/Recognition/weather/Forward10"
python -m airwatch.image_triple "$d" "$d/image_triple.json"
python -m airwatch.image_triple_results "$d" "$d/image_triple.csv" "$d/image_triple_pairs.csv" --model "$d/image_triple.json"
python -m airwatch.image_triple_stream --check "$d" --model "$d/image_triple.json"
python -m airwatch.image_triple_stream --check "$d" --cache stale_position --method auxiliary --count 2 --model "$d/image_triple.json"
python -m unittest airwatch.test_image_triple
```

On 27 December 2026 UTC training and calibration ran from 06:24:10 to 06:24:21 and evaluation from 06:24:49 to 06:25:11. Each history covers up to 16 simulated seconds. Sequential replay reproduced 1 / 70 / 27 calls (control / forward / backward) over 1,080 histories, plus separate 540-history checks on the stale-position and duplicate-filtered paired cases. All release decisions matched with point differences below 0.000001 m. CPU p95 was 0.61 ms over 13,575 report calls on the original data, excluding camera ingestion, rendering, detection and I/O.
