# A stale cache can defeat the 1 Hz camera check

**Recalibration alone removed most false calls. It also eliminated nearly all backward detections.** On a new synthetic test where the API fell one released report behind, the [previous network](IMAGE_TRIPLE.md) triggered in 918 of 18,000 unshifted episodes. Calibrating that same network against several cache failures reduced the count to one. Backward support fell from 2,106 to zero. Training on cache examples recovered 94 backward shifts with six false calls.

[Decisions, errors and delays](metrics/pulse/image_cache.csv) · [Paired comparisons](metrics/pulse/image_cache_pairs.csv) · [Controls across variants](metrics/pulse/image_cache_union.csv) · [Parameters](metrics/pulse/image_cache.json)

## What the reader sees

The [five-report comparison](IMAGE_CONTEXT.md) separates the effect of waiting longer from the information in two additional observations. It also tests giving the most confusing unshifted histories more weight during training.

The camera provides already delivered bearings. The API provides release time, comparison time, position and velocity. The original measurement time is hidden. An older payload can receive a new comparison time even when the visible aircraft follows a smooth path. The model must distinguish that case from a true displacement. It cannot determine the cause of a mismatch.

```powershell
python -m airwatch.image_cache_stream --demo 100 --depth 0
python -m airwatch.image_cache_stream --demo 100 --depth 1
python -m airwatch.image_cache_stream --demo 100 --depth 0 --method history --policy original
```

In the exact approach example, the broad model estimates +83.7 m at release 9.6 s without added caching. With one extra cached report it abstains. The earlier model on the first example estimates +80.4 m at 6.6 s. The demo changes cache behavior over a fixed interval. The benchmark randomizes that interval. The CLI also accepts the [three-fix local input format](IMAGE_TRIPLE.md). It never requires a position measurement timestamp and ignores that field if supplied.

## One report behind

Each row uses 18,000 controls and 18,000 displaced histories per direction. Pairs show **forward / backward** counts. Support requires a correct first call beyond 10 m, the correct optical target on all three fixes, a true shift beyond 10 m in the declared direction and a quiet matched control. The last column counts supported calls within two seconds of the first released payload with a shift beyond 10 m. It excludes the time between physical onset and the first affected release.

| Network or rule | Calibration | False controls | Supported | Within two seconds |
|---|---|---:|---:|---:|
| Previous network | Original | 918 | 3,141 / 2,106 | 1,494 / 1,105 |
| Previous network | One | 11 | 2,492 / 76 | 1,155 / 24 |
| Previous network | Several | 1 | 1,954 / 0 | 827 / 0 |
| Eight-second pause | Original | 33 | 1,753 / 716 | 492 / 130 |
| Broad training | Original | 210 | 2,885 / 1,185 | 1,254 / 463 |
| Broad training | One | 12 | 2,217 / 210 | 883 / 108 |
| Broad training | Several | 6 | 2,082 / 94 | 814 / 69 |
| Consensus | Several | 0 | 1,693 / 33 | 669 / 21 |

Compared with the original network and calibration, broad training with the several policy reduced the false-call rate by 5.07 percentage points (paired SE 0.38). It lost 5.88 / 11.18 points of supported coverage (SE 0.16 / 0.29). Among supported calls its mean absolute errors were 21.20 / 25.68 m. Only 271 / 8 estimates were within 5 m. All 94 backward successes were on DA62 clips. The rule missed every backward A320neo shift and none of its supported estimates below 45 m were within 5 m.

A pause after a duplicate helps if duplicates reach the reader. With consecutive duplicates removed upstream, the eight-second rule with original calibration produced **727** false calls, identical to the original network. A pause is not a dependable freshness check.

## Failure modes beyond a single old message

| Added cache behavior | Previous, original | Previous, several | Broad, several |
|---|---:|---:|---:|
| None | 72 | 0 | 1 |
| One release behind | 918 | 1 | 6 |
| One behind, current velocity | 914 | 2 | 20 |
| One behind, duplicates removed | 727 | 1 | 5 |
| Two or three behind | 2,894 | 1 | 49 |
| Held position | 7,308 | 10 | 2 |
| Two or three behind, changing velocity bias | 2,654 | 0 | 58 |
| Cache allowed to rewind | 2,906 | 0 | 78 |

Each cell counts affected controls out of 18,000. Across all ten variants including the other two duplicate-filtered cases, the previous network with original calibration made 20,279 calls on 7,831 distinct base controls. With several calibration the same network made 16 calls on 11 base controls. Broad training with several calibration made 269 calls on 112 base controls. The union measures sensitivity across counterfactuals. It is not an expected operational rate.

## Design

- Use the [three-fix inputs and loss](IMAGE_TRIPLE.md) with 40 training and 64 calibration seeds. Test on fresh timing seeds 884000–884199, ten repeated evaluation clips and nine scenarios. Use paired blocks of 20 complete seeds for standard errors. The same clips limit generalization.
- Draw the cache start uniformly from 2–9 s and the duration from 2.5–8.5 s per seed and clip. Keep API and release epochs. Substitute a previously released payload with its matching displacement and truth for evaluation. Except in the rewind challenge, the cache can stall and advance but never go backwards. Hold repeats the last available position until normal updates resume. Depth counts releases, so losses affect elapsed time.
- One-release cases keep either old or current velocity. Deeper and held cases choose between them. The skew challenge keeps current velocity and ramps a signed 2–4 m/s bias over two seconds during the interval. Three cases suppress consecutive equal positions and verify identical suppression across signs. The original API timing, drops and changing state ages remain in every variant.
- Narrow training assigns one schedule per seed and clip from three original entries and four single-release variants. Broad training adds deep, duplicate-filtered deep and hold. The auxiliary network uses the same broad samples and predicts age as an extra training target. Consensus takes the weaker score and averages magnitudes. The four- and eight-second rules suppress scores from the old network for that long after each exact position repeat without dropping reports.
- Original calibration uses maxima on the original control histories. One takes a maximum across those histories and all four one-release interventions. Several adds the three deeper or held cases. Skew and rewind stay outside training and calibration. Each direction gets a nominal 0.05% tail on 8,064 controls. All seven rules have their own thresholds. Fixed target tails do not guarantee the same false-call rate on new data.
- The CSV includes all 18,000 histories even when caching hides the entire displacement. The observed column counts episodes with a released shift over 10 m. It is 17,996 for one release behind and 17,345 for hold. Delay and error means include only supported calls. The paired file compares against the original system, against the previous network with the same calibration policy, and against each method with original calibration. Exact-release error comparisons require support on both sides.

## Reproduce

Use the local Cadence836 camera cache and the original fit and calibration tapes from the [geometry study](IMAGE_GEOMETRY.md). Keep output filenames fresh.

```powershell
$r = "Results/Recognition/weather"
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.image_geometry_trials "$r/Cadence836" "$d" --panel cache884000x200 --until $until
python -m airwatch.image_cache "$d" "$d/image_cache.json"
python -m airwatch.image_cache_results "$d" "$d/image_cache.csv" "$d/image_cache_pairs.csv" "$d/image_cache_union.csv" --model "$d/image_cache.json"
python -m airwatch.image_cache_stream --check "$d" --model "$d/image_cache.json"
python -m unittest airwatch.test_image_cache
```

The new tape ran from 06:29:30 to 06:31:09 UTC on 27 December 2026, overlapping part of the 13 seconds of training and calibration. Evaluation took 43 wall seconds. Each history represents up to 16 seconds of releases. Sequential verification matched the batch decisions across 1,080 histories (0 / 37 / 3 calls for control / forward / backward). Two further 540-history checks covered deep and duplicate-filtered inputs. Maximum estimate difference was below 0.000001 m. CPU p95 was 0.77 ms over 13,647 report calls, excluding rendering, image processing, frame ingestion and I/O. No live default was changed.
