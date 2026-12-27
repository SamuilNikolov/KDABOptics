# Do two more camera observations help at 1 Hz?

**Five reports improved forward coverage in a matched experiment. They failed to reliably resolve backward shifts.** With the API one report behind, the five-report model supported 397 forward and 64 backward shifts. Masking the two earliest observations gave 299 and 82 on exactly the same eligible windows. Both tests had 10,800 histories per direction.

Giving the most confusing unshifted examples extra weight during training improved both counts to 650 and 143. This came with six false calls versus two for ordinary training. The earlier three-report model still found substantially more forward shifts. These tests use hidden measurement times and synthetic optical observations.

[All results](metrics/pulse/image_context.csv) · [Paired differences](metrics/pulse/image_context_pairs.csv) · [Models and thresholds](metrics/pulse/image_context.json) · [Cache design](IMAGE_CACHE.md)

## Local example

The [same-view calibration study](IMAGE_LOCAL.md) holds these weights fixed and varies the set of unshifted histories used to choose thresholds.

```powershell
python -m airwatch.image_context_stream --demo 100 --method five
python -m airwatch.image_context_stream --demo 100 --method hard
python -m airwatch.image_context_stream --demo 100 --method hard --depth 1
```

At 70 m/s with 0.3 s hidden lag, the first replay estimates +94.4 m at 9.6 s and the second +68.3 m at 7.6 s. Adding one cached release in the third example hides the same +100 m displacement. The local reader uses the [same JSONL inputs](IMAGE_TRIPLE.md) and discards sample timestamps. Each report freezes its own exposure at release. The five-report window never reaches back to pick a better image after a later delivery.

## Separating extra information from extra waiting

All rows use the several calibration policy from the [cache study](IMAGE_CACHE.md), with separate thresholds per method. Each row uses the same 10,800 controls plus 10,800 forward and 10,800 backward histories where the API falls one release behind. Paired values show **forward / backward** counts. Support requires a correct first decision beyond 10 m, true displacement beyond 10 m, verified associations and a quiet matched control. The final column counts supported estimates within 5 m of the displacement at that release.

| Method | False controls | Supported | Within 5 m |
|---|---:|---:|---:|
| Earlier three-report system | 3 | 1,183 / 58 | 161 / 7 |
| Same network waiting for five | 3 | 1,263 / 39 | 177 / 8 |
| Matched training with two reports masked | 0 | 299 / 82 | 55 / 5 |
| Five reports | 2 | 397 / 64 | 59 / 9 |
| Five with hard negatives | 6 | 650 / 143 | 100 / 13 |
| Five with auxiliary age prediction | 5 | 370 / 132 | 62 / 17 |
| Five with both training changes | 2 | 486 / 59 | 85 / 7 |
| Consensus | 0 | 738 / 50 | 105 / 9 |

The earlier system had an eligible triple in every history. Requiring a chain of five left 10,571 / 10,522 eligible. The frozen network retains its weights and three-report inputs but recalibrates on this reduced set of opportunities. It is a practical timing comparison. For an input-only comparison use the masked and unmasked five-report fits. Both use the same examples, initialization, input width, training order and eligibility.

- Restoring the two earlier reports gained 0.91 percentage points of forward support (paired SE 0.15) and lost 0.17 points backward (SE 0.12).
- Hard-negative weighting versus ordinary five-report training gained 2.34 / 0.73 points (SE 0.16 / 0.14). False controls increased by 0.037 points (SE 0.032). The nominal calibration targets do not force identical observed false-call rates.
- Of 2,700 histories per direction with 10–25 m shifts, hard-negative training supported just three / two. Even in the 25–45 m band it supported only 21 / 10. Across both bands none of those estimates were within 5 m. All 143 backward successes across sizes occurred on DA62 clips.

## Cache stress

When the API fell two or three releases behind, consensus reduced false calls from 38 to five compared with the previous three-report system. It also reduced forward support from 956 to 649 and backward support from 82 to 73. The paired change in false calls was −0.31 points (SE 0.08). On the separate rewind test, consensus still made 44 false calls. Zero observed failures on one case do not establish reliability. No tower or live detector defaults changed.

## Method

The previous three-fix features give 32 quantities. Append four optical inputs for each of the two preceding reports and ten motion inputs for each of the two additional intervals. Require all three overlapping triples to pass the same optical continuity checks. A break anywhere in the chain forces the reader to rebuild it. Detections use only the available observations. Verification uses the five hidden association labels after the first decision.

All five new fits use 72,276 eligible training examples, with 42,120 neutral or unverified, 15,547 forward and 14,609 backward. The masked fit zeros the 28 additional inputs. For the hard-negative fits, train normally for five epochs. At the beginning of each of the remaining 17 epochs, find the largest non-neutral logit minus the neutral logit on each unshifted training history. Weight that sample's classification gradient fivefold. No scoring labels from test or future releases enter inference.

The auxiliary training loss predicts age as a training target. The joint model uses both changes. Consensus takes the lower directional score and mean predicted magnitude of the hard-negative and joint models. All methods share the original cache mixtures and direction-specific calibration procedure. These are individual training runs. The paired standard errors cover timing draws on fixed synthetic views and exclude uncertainty from random training restarts.

## Rebuild

Use the previous fit and calibration tapes and the published [cache weights](metrics/pulse/image_cache.json). Use fresh output paths.

```powershell
$r = "Results/Recognition/weather"
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.image_geometry_trials "$r/Cadence836" "$d" --panel context885000x120 --until $until
python -m airwatch.image_context "$d" "$d/image_context.json"
python -m airwatch.image_context_results "$d" "$d/image_context.csv" "$d/image_context_pairs.csv" --model "$d/image_context.json"
python -m airwatch.image_context_stream --check "$d" --model "$d/image_context.json"
python -m unittest airwatch.test_image_context
```

The 120 new timing seeds 885000–885119 reuse the ten synthetic evaluation clips. Each seed includes nine scenarios per clip. Ten blocks of 12 seeds preserve matched comparisons. Generation ran from 06:37:12 to 06:38:05 UTC on 27 December 2026 and overlapped training and calibration from 06:37:49 to 06:38:04. Evaluation took 33 wall seconds. Each history covers up to 16 seconds of releases.

Sequential checks reproduced all decisions and release times across 1,080 ordinary and 540 each of the deep-cache and single-release histories, with distance differences below 0.000001 m. CPU p95 on 13,146 ordinary release calls was 1.04 ms, excluding camera ingestion, rendering, image processing and I/O.
