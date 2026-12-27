# Does calibrating on the same camera views improve the 1 Hz comparison?

**Local calibration found more forward shifts but lost backward shifts.** With the API one release behind, the three-report network went from 1,731 to 2,077 supported forward calls and from 87 to 13 supported backward calls. False calls fell from seven to three in 14,400 controls. The paired change in false calls is too small to distinguish confidently from timing variation.

No model was retrained. The local calibration uses different timing draws on the same ten synthetic clips. The original calibration uses 14 other clips and fewer histories. View, traffic mix and calibration sample size all change. This experiment cannot isolate the effect of camera location.

[Results](metrics/pulse/image_local.csv) · [Paired changes](metrics/pulse/image_local_pairs.csv) · [Thresholds](metrics/pulse/image_local.json) · [Frozen models](IMAGE_CONTEXT.md)

The [camera and timing comparison](IMAGE_BEARING.md) uses this same panel to separate angular precision from uncertainty in the position timestamp.

## Replay

```powershell
python -m airwatch.image_local_stream --demo 100
python -m airwatch.image_local_stream --demo 100 --depth 1
python -m airwatch.image_local_stream --demo 100 --method hard
```

The three-report network gives +83.09 m at 8.6 s in the first example and abstains after one cached update is added. The five-report model trained on difficult controls gives +68.28 m at 7.6 s in the third. These are exact approach illustrations with 0.3 s of hidden lag. For a local input stream, use the [camera and API event format](IMAGE_TRIPLE.md). The reader uses no measurement timestamp. The default policy takes the maximum over eight calibration variants per control history.

## What changes with the calibration population?

The table uses one fixed network (`broad`), the stricter nominal budget and the one-release cache case (`pair`). Each row has 14,400 unshifted controls and 14,400 shifted histories per direction. Paired counts give **forward / backward** results. A supported first call requires verified optical links, a correctly signed estimate and current shift both beyond 10 m, and silence on the matched control. The final column counts supported estimates within 5 m of the shift on that release.

| Calibration population | False controls | Supported | Within 5 m |
|---|---:|---:|---:|
| Other views, worst of eight | 7 | 1,731 / 87 | 199 / 6 |
| Same views, original feed | 110 | 2,456 / 641 | 322 / 47 |
| Same views, random cache mixture | 4 | 2,198 / 17 | 272 / 0 |
| Same views, eight variants pooled | 5 | 2,292 / 50 | 283 / 5 |
| Same views, worst of eight | 3 | 2,077 / 13 | 248 / 0 |
| Known cache scenario, diagnostic only | 25 | 2,233 / 201 | 280 / 9 |

Changing from the other-view maximum to the same-view maximum gained 2.40 percentage points forward (paired SE 0.16) and lost 0.51 points backward (SE 0.10). The change in false calls was −0.028 points (SE 0.052). Mean absolute error on supported calls was 21.43 / 20.62 m under the new thresholds. All 13 backward successes were on DA62 clips. None was accurate within 5 m. For 10–25 m shifts only 38 / 0 of 3,600 histories per direction were supported.

### Changing the delay pattern

The following counts use the same fixed three-report network. The first three numeric columns count affected controls. The last column gives supported calls for the same-view maximum policy.

| Added cache behavior | Other views, worst | Same views, original feed | Same views, worst | Supported |
|---|---:|---:|---:|---:|
| None | 1 | 26 | 3 | 2,268 / 0 |
| One release | 7 | 110 | 3 | 2,077 / 13 |
| Two or three releases | 67 | 354 | 21 | 1,712 / 40 |

With two or three releases of caching, the local maximum reduced the control rate by 0.32 percentage points (SE 0.13), gained 1.87 points forward (SE 0.11) and lost 0.67 points backward (SE 0.13). Calibrating solely on the original feed let too many stale unshifted positions pass as discrepancies.

## Calibration protocol

- Use the [cache interventions](IMAGE_CACHE.md) and frozen [three- and five-release models](IMAGE_CONTEXT.md). For each control, take the maximum directional score across eligible releases. Split each total nominal tail budget equally between directions. Strict uses 0.1% and wide uses 0.5% per history. These are calibration targets. They do not guarantee a particular held-out false-call rate.
- `external` uses the worst score across eight matched cache variants for each of 8,064 controls on the other views. The local alternatives use 18,000 unshifted histories (884000–884199). Earlier studies evaluated these histories. This study reuses only the controls for threshold selection.
- `natural` uses the original 1 Hz feed including its existing latency, drops and stale state. `mixture` randomly assigns a single cache scenario per seed and clip with extra weight on original timing. `pooled` stacks all eight variants of each history with equal weight. Those 144,000 scores share the underlying 18,000 histories. `worst` retains just the largest score across those variants for each history.
- `matched` assumes the cache scenario is known and uses only that scenario's controls. This diagnostic has privileged knowledge of the test condition, including skew and rewind when selected. It does not establish that the condition can be inferred. The CLI requires both `--check` and an explicit `--cache` for this policy.
- Test all policies on disjoint timing seeds 886000–886159. Each of ten clips has nine lag and shift scenarios per seed. Ten blocks of 16 seeds preserve paired comparisons. The paired file compares against the same model with external thresholds and against the three-report model with the same calibration. This quantifies variability on fixed views. It does not establish performance on new footage.
- The same clock error can look like an along-track shift. Thresholds alone cannot identify interference or its source. The results do not change the live tower.

## Rebuild

Use the local Cadence836 camera cache, the original calibration tapes and the [884000 control panel](IMAGE_CACHE.md). The threshold file records the digest of the specific model artifact. Choose fresh output filenames.

```powershell
$r = "Results/Recognition/weather"
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.image_geometry_trials "$r/Cadence836" "$d" --panel local886000x160 --until $until
python -m airwatch.image_local "$d" "$d/image_local.json"
python -m airwatch.image_local_results "$d" "$d/image_local.csv" "$d/image_local_pairs.csv" --thresholds "$d/image_local.json"
python -m airwatch.image_local_stream --check "$d" --cache pair --thresholds "$d/image_local.json"
python -m unittest airwatch.test_image_local
```

The new tapes ran from 06:41:58 to 06:43:09 UTC on 27 December 2026. Calibration overlapped from 06:42:31 to 06:42:57 and evaluation took 47 wall seconds. Each episode includes up to 16 simulated seconds of releases. Sequential replay matched the batch decisions on 1,080 one-release histories (0 / 59 / 0 calls for control / forward / backward). Two additional 540-history checks covered matched deep-cache and pooled duplicate-filtered inputs. Maximum distance difference was below 0.000001 m. CPU p95 was 0.41 ms over 13,401 one-release report calls, excluding rendering, detection, frame ingestion and I/O.
