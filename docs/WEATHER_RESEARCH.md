# Rain and aircraft shape experiments

The [optical pipeline](RECOGNITION.md) uses the calibrated KDAB detail lens. Every experimental inference option works on recorded images without an aircraft report. The six fisheye search cameras have a different task. Speed here refers to a single detail aperture.

## Held-out results

**The guarded pipeline recovered more aircraft types but had higher bearing errors and a persistent secondary-aircraft failure.** The [frozen comparison](#sealed-weather-comparison) ran both settings on 20 previously reserved synthetic weather clips. These are mostly repeated views of familiar flight paths. Frame counts measure coverage over time and do not represent independent flights.

The [matched results](metrics/reserve_811/group.csv) count only fully projected outlines. Primary means the aircraft used to frame the shot. Secondary means other aircraft in that same view. Missed means no assigned detection. Withheld means a detection without a type. The last column uses only observations located by **both** settings.

| Condition and role | Setting | Projected | Correct | Wrong | Withheld | Missed | Matched bearing p95 |
|---|---|---:|---:|---:|---:|---:|---:|
| Light, primary | Rank | 5,383 | 5,201 | 0 | 105 | 77 | 0.025114° |
| Light, primary | Guarded | 5,383 | 5,213 | 0 | 93 | 77 | 0.032226° |
| Squall, primary | Rank | 5,298 | 4,908 | 81 | 227 | 82 | 0.026832° |
| Squall, primary | Guarded | 5,298 | 4,953 | 73 | 192 | 80 | 0.034270° |
| Light, secondary | Rank | 2,240 | 19 | 79 | 423 | 1,719 | 0.030977° |
| Light, secondary | Guarded | 2,240 | 578 | 197 | 589 | 876 | 0.032487° |
| Squall, secondary | Rank | 2,201 | 4 | 60 | 362 | 1,775 | 0.034553° |
| Squall, secondary | Guarded | 2,201 | 575 | 196 | 462 | 968 | 0.036581° |

* **Primary aircraft.** Guarded returned 10,166 correct types out of 10,681 opportunities (95.18%). Rank returned 10,109 (94.64%). The [exposure transitions](metrics/reserve_811/transitions.csv) show 70 newly correct answers and 13 lost. All 73 guarded errors came from calling the B739 an A320neo during the squall landing. The matched primary bearing samples numbered 5,305 in light weather and 5,215 in the squall. Rank had lower angular error at the 95th percentile in both.
* **Secondary aircraft.** Guarded returned 1,153 correct types out of 4,441 opportunities (25.96%). Of the 1,546 calls it made, 393 were wrong. Every one of those [errors](metrics/reserve_811/confusion.csv) labeled a DA62 as DA42 during a C172P departure. Neither method returned a single correct secondary DA62 label. Guarded’s longest [continuous error](metrics/reserve_811/episodes.csv) lasted 6.55 seconds across 197 consecutive observations. The matched secondary angle samples numbered only 494 and 426.
* **Runtime.** On this Windows laptop, guarded [analysis p95](metrics/reserve_811/timing.csv) was 15.93 ms in light weather and 15.91 ms in the squall. One analysis exceeded 33.33 ms. Rank took 14.11 ms and 13.76 ms at p95, with no overrun. Rendering, decoding and delivery are excluded. Guarded made one additional call at a frame edge. Rank made eight at edges and three with no assignment. Neither made duplicate calls.

Use these results to plan a supervised field pilot. They do not validate automatic aircraft identification, spoofing alerts or real-world localization. Retain the primary and secondary breakdowns in any publication. The same clips cannot serve as a fresh test after further changes.

The [audit manifest](metrics/reserve_811/manifest.json) includes the original and repository-normalized CSV hashes. See [per-clip counts](metrics/reserve_811/clip.csv), [per-aircraft counts](metrics/reserve_811/aircraft.csv) and [all exceptional calls](metrics/reserve_811/errors.csv). The separate descriptive episode table groups consecutive wrong assignments by clip, method, reference type and predicted type. It splits across gaps longer than 100 ms and measures time from the first to last wrong exposure. Generate it after the audit with `python -m airwatch.error_episodes <fingerprint> SealedErrors811`.

## How much zoom the weather trials use

The [development camera audit](metrics/wx_development_views.csv) covers 40 clips from Dry, Rain, Showers and Heavy. Within each aircraft and maneuver, all four captures had identical recorded camera position, axes, focal length and field of view. Each film contained 541 slots. The table counts distinct scene times separately for each recording. Compare the same timestamps when testing two methods on a film. Frame numbers alone can drift across conditions.

The camera framing varies by pass. The DA42 and DA62 departures use 8° and 9.5° horizontal fields respectively. Their landings use 6° and 6.5°. Across all five aircraft the range is 4.5° to 9.5°. The recorded geometry passes the centered 1280 × 720 pinhole, orthonormal axis and focal length checks. These tests measure classification in preselected views. Differences in framing and apparent size can correlate with the target. Repeat with a fixed physical lens across aircraft to measure transfer to a stationary phone. Evaluate wide-view acquisition separately.

## Model errors by aircraft angle and size

Run `python -m airwatch.view_bench ViewAspect817 --seeds 811 812 813 814 815 816 817` in a fresh output directory. The [432 measured groups](metrics/aspect_models_817.csv) come from 42 completed full-rate CPU replays on the same ten heavy-rain clips. The scorer checks every frame index against the visible original exposures and reconciles all four outcomes with each saved summary. Each family produced 37,429 decisions on 5,347 unique primary exposures. The seven trainings repeat the same flights. The groups overlap and cannot be summed across variables.

| Training configuration | Correct per exposure | Wrong | Withheld | Missed |
|---|---:|---:|---:|---:|
| Detect | 75.12% | 1,241 | 6,173 | 1,897 |
| Standard | 83.44% | 801 | 3,500 | 1,897 |
| Balanced | 85.15% | 501 | 3,161 | 1,897 |
| Twin | 83.03% | 568 | 3,887 | 1,897 |
| Unpaired | 84.78% | 814 | 2,986 | 1,897 |
| Wide | 86.15% | 540 | 2,748 | 1,897 |

These use the 1.2-second baseline with the timed motion search. Compared with Balanced, Wide gained 374 correct answers at a cost of 39 more errors. All six shared a 0.03318° p95 bearing error among localized targets. See [training recipes](../airwatch/weather_campaign.py) and [replay settings](../airwatch/weather_follow.py). These scores are separate from the six-second guarded candidate.

Aspect is the 3D angle between the aircraft nose and the vector toward the camera. Zero is head-on. Bins include the lower edge and exclude the upper edge. On the DA62 landing at 8–10°, Balanced made 347 wrong decisions on 244 frames repeated seven times. Correct coverage was 28.86% at a median 1,413 m and 115 px. At 10–12° it reached 88.13% with zero errors at 1,152 m and 140 px. The departure at 8–10° had zero errors but 469 missed and 139 withheld decisions out of 1,071. These passes couple angle, range, background, pose and time in track. An angular cutoff alone would discard useful answers.

### Eighth training repeat and sensitivity to paint

Run `python -m airwatch.recipe_repeat RecipeRepeat818 --seeds 811 812 813 814 815 816 817 818` to reconcile the [per-training records](metrics/recipe_samples_811_818.csv), [totals](metrics/recipe_totals_811_818.csv) and [within-seed changes](metrics/recipe_deltas_811_818.csv). The checks compare the segmentation weight hashes, training settings, shared input cache names and completed replay summaries. Each training sees the same ten development flights. The full-rate rain totals pool 42,776 primary decisions per family. All six methods missed 2,169.

| Method | Correct | Wrong | Withheld | Tail switches / jointly answered | Body switches / jointly answered |
|---|---:|---:|---:|---:|---:|
| Detect | 32,227 | 1,401 | 6,979 | 862 / 9,664 | 568 / 7,295 |
| Standard | 35,566 | 886 | 4,155 | 136 / 9,884 | 413 / 7,327 |
| Balanced | 36,618 | 550 | 3,439 | 54 / 11,163 | 323 / 8,141 |
| Twin | 35,750 | 621 | 4,236 | 35 / 10,653 | 263 / 7,724 |
| Unpaired | 36,574 | 867 | 3,166 | 363 / 10,673 | 374 / 7,724 |
| Wide | 36,955 | 601 | 3,051 | 41 / 11,372 | 321 / 8,087 |

The tail and body columns use separate every-third-frame Diamond image edits. Comparing Unpaired with Balanced changes both training augmentation and consistency loss. Across all eight seeds, Balanced improved correct coverage and reduced wrong calls for each edit family. Its mean correct-coverage gains were 8.39 percentage points on tails and 8.79 on bodies. On the original rain recordings its gain averaged only 0.10 points. Unpaired surpassed Balanced on the unedited DA42 in seven seeds.

Twin increases both Diamond weighting and consistency strength from Balanced. It lost DA62 correct coverage in every seed, averaging a 7.01-point drop. Doubling outline network width from Twin to Wide with those settings fixed increased overall rain coverage by 0.71–4.84 points in every seed. Against Balanced, Wide gained 337 correct calls overall but added 51 errors. Its DA62 wrong rate increased in six seeds.

Changes in availability remain important. Balanced switched type on 54 jointly answered tail edits, yet 3,531 of 17,376 comparisons changed once new and missing answers were included. For body edits the corresponding count was 2,811 of 11,584. The delta table divides every metric by all opportunities in its matching subset, including switches, to keep denominators constant across methods. Neither these repeated trainings nor the edited images provide independent field validation.

### Separating outline width from the Diamond training weights

Run `python -m airwatch.broad_trial 811` to check the existing training inputs and preview the commands. Add `--execute` to run the three stages in sequence. Keep the four original training folders, Edge mask, Robust detector and cached outline groups for this seed. Rerunning verifies saved results. After inspecting an interruption, add `--resume` to retry a stage without its final receipt. Changed receipts fail validation.

Broad doubles Balanced’s hidden width while keeping the same seed, training groups, 20 epochs, consistency penalty of 1.5 and Diamond weight of 1.0. Twin and Wide provide the corresponding width comparison with a penalty of 3 and weight of 1.8. Compare each pair on identical heavy-rain clips at every frame and on Diamond repaint probes every third frame. Count missing detections, withheld calls and wrong types separately. A paint switch requires a type decision on both views. The same flights appear in every comparison. Concurrent training can affect processor timings. This study stays separate from the reserved flights.

After the three stages finish, run `python -m airwatch.broad_audit BroadAudit811 811`. Append completed seed numbers and choose a fresh output name for a repeat. The audit checks the receipts and matches the frame indices to each film’s unique visible exposures. The transitions table distinguishes newly correct answers, lost correct answers and direct swaps between right and wrong. The angular percentile includes all detections, even if the classifier withheld the type. The paint table measures changes relative to each model’s own unedited replay. Its counts span several edits per exposure. The timing table reports the slowest clip’s 95th percentile for each run.

#### First three width repeats

Run `python -m airwatch.broad_audit BroadCheck813 811 812 813`. The [paired totals](metrics/width_totals_813.csv) cover the same 5,347 visible frames in each training repeat. All four recipes missed 810 of the 16,041 opportunities across seeds. The detector and localization matched frame for frame within each seed. These are single-mask development comparisons with 1.2 seconds of history.

| Recipe | Correct | Wrong | Withheld | DA62 correct of 3,198 | DA62 wrong |
|---|---:|---:|---:|---:|---:|
| Balanced | 13,780 | 172 | 1,279 | 1,782 | 162 |
| Broad | 13,999 | 240 | 992 | 1,745 | 231 |
| Twin | 13,384 | 211 | 1,636 | 1,539 | 203 |
| Wide | 13,782 | 242 | 1,207 | 1,629 | 233 |

Doubling Balanced’s width added 219 correct calls but also 68 errors. [By seed](metrics/width_rain_813.csv), correct answers changed by −38, +115 and +142. Wrong calls increased on all three. On tail edits, Broad produced 274 errors versus 191 for Balanced. On body edits, the published label switched 145 times in 3,094 paired calls versus 117 in 3,049. These results give no reason to promote Broad for livery robustness. The [CPU measurements](metrics/width_timing_813.csv) are the maximum clip p95 per run under varying concurrent workloads.

The [recurrence table](metrics/width_persistence_813.csv) counts each visible exposure once across all twelve runs. At least one run was wrong on 144 exposures. On 357 none reported a type. All twelve misidentified the DA62 as DA42 on landing frames 188–209, a continuous run of 22 frames. Median projected width there was 120 px and median nose-to-camera angle was 9.825°. This is a useful development failure to replay across the remaining seeds. The single flight cannot establish a general angular threshold.

#### Eight width repeats

Use `python -m airwatch.broad_audit BroadCheck818 811 812 813 814 815 816 817 818` and `python -m airwatch.landing_window ReleasePair811 LandingWindow818 811 812 813 814 815 816 817 818`. The [full comparison](metrics/width_totals_818.csv) includes 42,776 opportunities per recipe on the same 5,347 rain exposures. Every recipe missed 2,169 times.

| Recipe | Correct | Wrong | Withheld | DA62 correct of 8,528 | DA62 wrong |
|---|---:|---:|---:|---:|---:|
| Balanced | 36,618 | 550 | 3,439 | 4,743 | 471 |
| Broad | 37,400 | 585 | 2,622 | 4,961 | 533 |
| Twin | 35,750 | 621 | 4,236 | 4,145 | 532 |
| Wide | 36,955 | 601 | 3,051 | 4,683 | 570 |

The wider model gained correct calls in seven of eight Balanced repeats and all eight Twin repeats. The [paired width effects](metrics/width_effects_818.csv) are measured in percentage points per exposure within each seed. The interaction subtracts the Balanced width effect from the Twin width effect. The latter was larger by 0.99 points on average. The Twin recipe changes the consistency penalty and Diamond weighting together.

The additional repeats changed the DA62 result. Across eight seeds Broad gained 218 correct DA62 calls over Balanced, but added 62 errors. On the departure Broad reduced errors by 29. On the landing it added 91. On Diamond tail edits Broad changed fewer decisions overall (3,165 versus 3,531), yet returned more wrong types (638 versus 574). On body edits it switched type on 301 of 8,361 paired calls versus 323 of 8,141. The results do not establish livery independence.

Across the [32 runs](metrics/width_persistence_818.csv), 276 distinct exposures received at least one wrong call and 297 never received a type. All 32 misidentified the same 22 DA62 landing frames as DA42. In [the five additional repeats](metrics/width_cohorts_818.csv) Standard also made 77 errors in 110 opportunities there and withheld the other 33. These are repeated trainings on one test scene. Changing width alone did not fix the failure. [Per-run CPU timings](metrics/width_timing_818.csv) include large workload-dependent stalls and should not be used to rank model speed.

#### Comparing the seven training recipes

Run `python -m airwatch.training_matrix TrainingCheck818 811 812 813 814 815 816 817 818` after the matching development jobs finish. This combines the recipe and width studies, checks their three shared families for identical counts on every seed, aircraft, phase and treatment, and keeps paint changes separate from the original rain replay. A run that includes later seeds reports the first eight and the additional repeats separately.

The totals table distinguishes coverage, errors per opportunity and errors among published calls. In each paired comparison a recipe wins a seed if it produces at least as many correct calls and no more wrong calls, with at least one strict improvement. A tradeoff means that it changed both counts in the same direction. A tie means that both counts matched. The undominated count shows how often no other recipe won against that recipe on that seed. These comparisons give equal weight to the same simulated exposures within each repeat. The repeated trainings measure sensitivity to initialization and training randomness on familiar scenes.

#### Final comparison across twelve training seeds

The [completed matrix](metrics/training_822/totals.csv) covers **5,347 distinct primary exposures** on ten heavy-rain development clips. The same exposures were evaluated twelve times, giving 64,164 opportunities per recipe. Every recipe missed 3,257. The results describe retraining variability on these clips. Only the separate [sealed weather comparison](#held-out-results) measures the guarded pipeline on reserved conditions.

| Recipe | Correct | Wrong | Withheld | DA42 correct / wrong | DA62 correct / wrong |
|---|---:|---:|---:|---:|---:|
| Detect | 47,904 | 2,177 | 10,826 | 6,133 / 1,418 | 9,714 / 242 |
| Standard | 52,656 | 1,177 | 7,074 | 11,061 / 20 | 4,743 / 1,120 |
| Balanced | 54,824 | 733 | 5,350 | 11,116 / 1 | 7,202 / 630 |
| Twin | 53,601 | 817 | 6,489 | 11,188 / 0 | 6,410 / 703 |
| Unpaired | 54,940 | 1,116 | 4,851 | 11,390 / 1 | 6,802 / 957 |
| Wide | 55,532 | 803 | 4,572 | 11,300 / 9 | 7,185 / 766 |
| Broad | 56,033 | 762 | 4,112 | 11,346 / 16 | 7,445 / 704 |

Broad returned the most correct types. Balanced made the fewest errors overall. The two [traded more correct labels for more errors](metrics/training_822/pairs.csv) on eight of twelve seeds. Detect, the original mask and outline with the trained detector, performed best on DA62 alone but made 1,418 DA42 errors in 12,804 opportunities. The two Diamonds appear in different shots, so the results cannot justify choosing a head based on the true aircraft.

In the [final repeat](metrics/training_822/windows.csv), every retrained silhouette head again called the DA62 a DA42 throughout landing frames 188–209. Detect withheld all 22 labels. Across all twelve repeats the six retrained recipes never correctly classified this interval. The [single-seed policy check](metrics/repeat_822/decisions_totals.csv) reproduced all 30 comparable counts by policy and aircraft from the fusion evaluation. In the [paired paint test](metrics/repeat_822/paired_stability.csv) for seed 822, requiring agreement eliminated wrong types but also reduced correct identification across all six finishes from 483 to 139 of 724 opportunities.

To reproduce the cumulative results, use the two eleven-seed commands below with output names `TrainingCheck822` and `LandingWindow822` and append `822` to each seed list. For the final repeat alone, run `python -m airwatch.decision_pairs DecisionPairs822 822`, `python -m airwatch.paired_paint PairedPaint822 822` and `python -m airwatch.paired_paint_audit PairedCheck822 822`. Use fresh destinations. The earlier results below preserve the eleven-seed cohort used to fit the decision tables.

#### Eleven training repeats

For [these totals](metrics/training_821/totals.csv), use `python -m airwatch.training_matrix TrainingCheck821 811 812 813 814 815 816 817 818 819 820 821`. Every recipe had 58,817 opportunities across the eleven repeats, including 2,982 misses. The first eight seeds reproduce all 210 prior rows of counts. These are development results on the same 5,347 primary exposures. The guarded release experiment is separate.

| Recipe | Correct | Wrong | Withheld | Errors among calls | Seeds undominated |
|---|---:|---:|---:|---:|---:|
| Detect | 44,104 | 1,980 | 9,751 | 4.30% | 0 |
| Standard | 48,547 | 1,017 | 6,271 | 2.05% | 3 |
| Balanced | 50,182 | 668 | 4,985 | 1.31% | 6 |
| Twin | 49,060 | 749 | 6,026 | 1.50% | 0 |
| Unpaired | 50,284 | 1,042 | 4,509 | 2.03% | 1 |
| Wide | 50,846 | 742 | 4,247 | 1.44% | 4 |
| Broad | 51,346 | 691 | 3,798 | 1.33% | 6 |

Broad gained 1,164 correct calls over Balanced but added 23 errors overall and 68 on the DA62. On just the three new seeds Broad gained 382 correct and made 12 fewer errors overall. The [paired counts](metrics/training_821/pairs.csv) show Broad winning three seeds, Balanced winning one and seven tradeoffs. Across 23,892 tail edits Broad changed fewer decisions than Balanced (4,553 versus 5,030) but made more errors (882 versus 825). For body edits it switched types on 381 of 11,417 jointly labeled observations versus 426 of 11,228. Both remain sensitive to paint.

Run `python -m airwatch.landing_window ReleasePair811 LandingWindow821 811 812 813 814 815 816 817 818 819 820 821` for the [22-frame DA62 failure](metrics/training_821/windows.csv). The earlier unanimous error no longer held across all repeats. Yet none of the six retrained silhouette recipes gave a single correct answer during frames 188–209 on any of the eleven seeds. Balanced made 190 DA42 calls in 242 opportunities and withheld the other 52. Broad made 204 and withheld 38. Detect was correct 47 times in this window with no wrong calls, including 43 correct answers from just two seeds. Its high overall error rate makes unrestricted fallback risky. The [44-run width comparison](metrics/training_821/persistence.csv) found errors on 296 distinct exposures and no type in any run on 297.

#### Do two visual decisions help?

Run `python -m airwatch.decision_pairs DecisionPairs821 811 812 813 814 815 816 817 818 819 820 821` for the [paired screen](metrics/decisions_821/totals.csv). All three arms use the same trained patch detector per seed. Detect here uses the bundled mask and outline, while Balanced and Broad use newly trained silhouettes. Only the two published visual labels enter the decision. The archived primary results have no track IDs. The screen checks the clip, frame, detection state, angular error, anchor error and other-track count for exact agreement and reproduces each original summary. It cannot measure stream performance, secondary aircraft or new paint combinations.

| Balanced with Detect | Correct | Wrong | Withheld | Errors among calls |
|---|---:|---:|---:|---:|
| Balanced alone | 50,182 | 668 | 4,985 | 1.31% |
| Require both to publish the same type | 40,481 | 41 | 15,313 | 0.10% |
| Withhold explicit conflicts | 48,773 | 468 | 6,594 | 0.95% |
| Fill unanswered types from Detect | 53,605 | 1,198 | 1,032 | 2.19% |
| Accept either unless they conflict | 52,196 | 998 | 2,641 | 1.88% |

Every row has another 2,982 missed exposures. Strict agreement reduced errors on all eleven seeds, but withheld every call in the 22-frame DA62 failure window. Its correct coverage fell from 85.32% to 68.83% of all opportunities. The DA62 accounted for 38 of the remaining 41 errors and lost 303 correct calls. It cost 4,546 correct DA42 calls and prevented zero DA42 errors. Filling unanswered types added 2,531 correct DA62 calls but increased DA42 errors from one to 441. Even two trained heads can share a mistake. Requiring Broad and Balanced to agree left 527 errors. These are exploratory comparisons on the same initialization repeats and scenes used to identify the problem.

#### Agreement under paint changes

Two heads can agree less often on the same aircraft after repainting it. The [six-finish comparison](metrics/paired_paint_821/stability.csv) uses four simulated Diamond clips with one shared detector and tracker per finish and two independent silhouette histories. The 7,964 opportunities are 724 primary exposure positions repeated across eleven training seeds. Each opportunity includes the original frame and five local luminance edits using projected mesh masks. Missing detections and abstentions both count as no published type. A changed result includes gaining or losing a type. A type switch requires at least two distinct published labels among the six versions. Those categories overlap.

| Visual rule | Correct on all six | Wrong on at least one | Never labeled | Changed result | Type switch |
|---|---:|---:|---:|---:|---:|
| Balanced alone | 4,164 | 599 | 381 | 3,419 | 538 |
| Require agreement | 1,236 | 86 | 620 | 6,108 | 64 |
| Withhold conflicts | 2,577 | 303 | 435 | 4,952 | 282 |
| Fill unanswered types | 5,714 | 930 | 352 | 1,898 | 929 |
| Accept either unless they conflict | 4,064 | 639 | 363 | 3,537 | 637 |
| Bundled silhouette alone | 2,721 | 2,274 | 382 | 4,861 | 2,126 |

Agreement suppressed many wrong answers but it gave the DA42 a correct label on all six finishes on only 116 of 3,982 opportunities, down from 2,930. On [tail edits](metrics/paired_paint_821/variants.csv), agreement made just three switches in 6,856 jointly answered comparisons against the original. It also withheld 13,522 of 23,892 answers. Filling unanswered types switched 903 times in 20,190 comparisons. Neither rule demonstrates livery independence.

Use `python -m airwatch.paired_paint PairedPaint811 811` once per seed with the matching output suffix, then `python -m airwatch.paired_paint_audit PairedCheck821 811 812 813 814 815 816 817 818 819 820 821`. The audit reconstructs the two control summaries, checks each policy against both labels and verifies the input records. The additional 51 dependency checksums collected at audit time match the earlier native study. Sampling used every third frame. Across 44 clip and seed combinations, the median [per-clip p95](metrics/paired_paint_821/timing.csv) was 11.76 ms and the largest was 16.09 ms. This times one grayscale image with both heads, excluding decoding, conversion, editing and rendering. The six variants ran serially.

#### Can a fusion rule learned on departures work on landings?

The [last repeat](metrics/transfer_822/rain.csv) tests a small decision table on seed 822. For each pair of published labels, count how often each proposed type was right or wrong on the opposite maneuver across seeds 811–821. Return a proposed type only if its correct count exceeds the wrong count multiplied by the chosen cost. Unseen pairs and ties give no type. The table uses original appearances only during fitting. This split applies to fusion alone. The underlying models use the existing training recipes. Seed 822 is another training repeat on familiar development clips, separate from the reserved weather evaluation.

| Rule | Correct of 5,347 | Wrong | Withheld | Correct on all six finishes of 724 | Wrong on any finish |
|---|---:|---:|---:|---:|---:|
| Balanced | 4,642 | 65 | 365 | 483 | 28 |
| Both agree | 3,563 | 1 | 1,508 | 139 | 0 |
| Fill unanswered types | 4,878 | 110 | 84 | 586 | 40 |
| Wrong costs 1 | 4,872 | 110 | 90 | 585 | 40 |
| Wrong costs 5 | 4,399 | 108 | 565 | 394 | 34 |
| Wrong costs 20 | 4,359 | 105 | 608 | 306 | 32 |
| Wrong costs 100 | 4,298 | 105 | 669 | 306 | 32 |

Every rule missed 275 primary exposures. Even the highest penalty left more errors than Balanced while losing 344 correct calls. It introduced 17 DA42 mistakes. [Paint results](metrics/transfer_822/paint.csv) also show the cost of agreement. It made no wrong call in the six-finish screen, but fewer than one in five exposures had a correct label on all six versions. Keep the [learned rules](metrics/transfer_822/rules.csv) experimental. The training frequencies do not transfer reliably between these two maneuvers.

Run `python -m airwatch.phase_transfer PhaseTransfer822 --freeze` after DecisionPairs821 and repeat without the flag after PairedPaint822. The first command saves the four tables and their inputs. The second checks them before scoring. The tables were fixed before scoring this comparison, after seed 822 full-rate outputs already existed.

#### Portable classifier timing

Use `python -m airwatch.outline_bench OutlineCPU818 811 812 813 814 815 816 817 818 --export`. The benchmark interleaves OpenCV DNN and ONNX Runtime with one CPU thread, one outline at a time. Every model receives 24 warmups followed by the same 256 nonempty segmenter outputs sampled from the seed 811 training cache. The order rotates so each of the eight combinations occupies every slot equally often. This measures input scaling, the classifier and the probability calculation. It excludes segmentation, tracking, image decoding and rendering. These training inputs serve only for runtime and numerical checks.

The [Windows measurements](metrics/outline_cpu_818.csv) below are medians of eight per-model 95th percentiles in microseconds. Each pair gives the initial run and a second run from the portable folder.

| Recipe | Model bytes | OpenCV DNN, µs | ONNX Runtime CPU, µs |
|---|---:|---:|---:|
| Balanced | 133,308 | 50.55 / 46.88 | 45.91 / 39.65 |
| Twin | 133,308 | 49.88 / 44.81 | 45.54 / 39.19 |
| Wide | 303,220 | 82.28 / 78.57 | 51.16 / 45.49 |
| Broad | 303,220 | 82.56 / 78.69 | 52.29 / 46.79 |

Both engines chose the same leading class for all 8,192 model and input pairs in both runs. The maximum absolute difference in class probabilities was 0.000000835 or less. The speed difference for a single head was under 0.04 ms in these summaries. That small saving alone is not enough to predict an improvement in live camera throughput.

To reproduce on Apple Silicon, copy the generated `portable` folder intact. From its parent directory use `python3 portable/outline_bench.py MacCPU --replay portable` in a native ARM64 environment with NumPy, OpenCV and ONNX Runtime installed. The replay checks the model and input files, compares predictions to the exported Windows OpenCV results and writes `MacCPU/run.json` and `MacCPU/scores.csv`. Check the machine architecture and compare both engines’ reference deltas and leader changes. The Windows runs used Python 3.13.0, NumPy 2.1.3, OpenCV 4.11.0 and ONNX Runtime 1.32.0. Apple hardware and Core ML remain unmeasured here.

#### Portable guarded replay from video

The [Windows replay results](metrics/guarded_portable_811.json) compare two patch detectors on the same decoded pixels. Both use the same OpenCV mask and outline networks, calibrated rays, tracker and release rules. Four native development clips contain 2,160 exposures and 3,134 track observations in heavy rain. Each includes all visible traffic. The extracted ONNX Runtime CPU replay matched every reference track ID, label, abstention and ray. Switching the detector to OpenCV changed 29 frames. It withheld 27 previously published types and released two previously withheld ones. No published label changed directly to another type. Maximum ray drift was 0.00203°. Matching the outline classifier alone therefore leaves a measurable difference in the pipeline.

Each cell below gives ONNX Runtime CPU / OpenCV DNN. Timings include the first frame, with other training running on the laptop. The serial totals include file decoding. Both timers exclude model loading, pixel hashing, rendering, transport and display. These single runs describe budget pressure under load. The Full HD departure exceeded 33.33 ms on 37 of 540 frames even with the faster observed backend.

| Clip | Inference p95, ms | With decode p95, ms | Over budget with decode | Changed frames vs reference |
|---|---:|---:|---:|---:|
| Blue DA42 departure, 720p | 20.22 / 22.12 | 23.67 / 25.56 | 0 / 1 | 0 / 0 |
| Blue DA42 departure, 1080p | 26.15 / 28.13 | 33.72 / 35.52 | 37 / 111 | 0 / 27 |
| Stock DA62 landing, 1080p | 21.84 / 23.95 | 29.36 / 31.31 | 3 / 8 | 0 / 0 |
| Stock DA62 landing, 720p | 15.79 / 16.19 | 19.21 / 19.42 | 1 / 0 | 0 / 2 |

The [follow-up with simulation labels](metrics/guarded_effects_811.json) reproduced the portable comparison counts and maximum ray drift on the original recordings. Every changed decision concerned the primary Diamond. On the Full HD blue departure, OpenCV lost 25 correct DA42 calls and gained two, reducing correct coverage from 289 to 266 of 540. On the 720p landing it lost two correct DA62 calls, from 506 to 504 of 540. Neither detector published a wrong type in this four-clip subset. Secondary coverage still had a large gap. The two landings each had 66 projected secondary opportunities and zero correct secondary calls. Keep ONNX Runtime CPU as the reference when testing a different laptop.

To repeat, run `python -m airwatch.portable_effects Results/Recognition/weather/NativePair811 path/to/opencv.json path/to/new_output` from the project. The command replays all four original recordings and saves the observations before loading simulated reference aircraft. It rejects a change in the portable aggregate comparison. Matching aggregates alone cannot establish identical individual frames on another machine.

Build a local kit from the completed development study with `python -m airwatch.portable_pack Results/Recognition/weather/NativePair811 KDAB_Guarded_811.zip`. Use a new filename. The kit contains the five checked weights, four unmodified videos, minimal camera records and scene clocks, inference code, source notes and reduced Windows reference outputs. Keep the kit local. No simulator, live feed, credentials or training data are needed to replay it.

On Apple Silicon, extract the same archive and follow its README in a native ARM64 environment. Run `python -m airwatch.portable_replay cpu.json` before testing `python -m airwatch.portable_replay coreml.json --backend coreml`. Confirm matching manifest hashes and decoded sensor pixel hashes before attributing differences to inference. The comparison matches tracks by ID within each frame. It measures reproducibility, and it cannot establish which labels are correct. Apple hardware remains untested and registering Core ML does not prove full accelerator execution.

#### Windows timing after training finished

Four more runs used the same extracted replay on AC power after the training, paint and rolling-readout workloads finished. Each started a fresh process. The order was ONNX Runtime CPU, OpenCV, OpenCV, ONNX Runtime CPU. The [16 clip measurements](metrics/portable_series_811/repeats.csv) reproduced the decoded pixel hashes and all reported comparison metrics for each backend. Median system CPU use ranged from 14.2% to 15.1% across runs, sampled once per second.

| Clip | ONNX Runtime CPU p95 with decode, ms | OpenCV p95 with decode, ms |
|---|---:|---:|
| Blue DA42 departure, 720p | 19.46 / 20.01 | 21.44 / 21.40 |
| Blue DA42 departure, 1080p | 31.70 / 28.22 | 30.84 / 29.97 |
| Stock DA62 landing, 1080p | 26.47 / 25.17 | 26.82 / 27.63 |
| Stock DA62 landing, 720p | 16.22 / 16.57 | 17.92 / 17.78 |

Neither backend exceeded 33.33 ms on a 720p frame in these repeats. At 1080p the combined decoding and inference time exceeded that budget on 21 of 2,160 frames for ONNX Runtime CPU and 11 of 2,160 for OpenCV. Deadline counts differed across repeats. The clip set is too small to rank backends across workloads. These measurements exclude image generation, transport, display, model initialization and the integrity checks between frames. They do not demonstrate a sustained 30 Hz camera stream.

To check this series against the archived Windows run, use `python -m airwatch.portable_series Results/Recognition/weather/GuardedCPU811/Serial docs/metrics/guarded_portable_811.json new_series`. The source folder contains replay outputs `1.json` through `4.json` and matching `1_cpu.json` through `4_cpu.json` logs with start, end and one-second CPU samples. The verifier checks the run order, lack of overlap, environment, decoded inputs and output comparisons before exporting timings.

## Fixed MicaPlex camera layouts

The same command projects aircraft hull vertices at the 5,347 original times into proposed cameras. It first checks the original projected widths to 0.001 px. The [geometry table](metrics/fixed_views_817.csv) contains the fleet and Diamond subsets. The local output adds each aircraft separately. It compares three sensor widths, nine horizontal pinhole fields on 16∶9 sensors and a circular 180° equidistant fisheye on square sensors. Each mount is level, then tested independently at ±2° yaw, ±1° pitch and +5° roll. The 07R and 07L headings are 233.33° and 253.49° true. The middle view aims at 243.41°. The pair counts a complete outline once at the larger available image width.

| Two 3840-wide detail cameras | Full outline at nominal aim | At least 180 px wide | Full outline at −2° / +2° yaw |
|---|---:|---:|---:|
| 8° | 5,226 | 5,226 | 3,557 / 3,998 |
| 10° | 5,347 | 4,871 | 4,532 / 4,803 |
| 12° | 5,347 | 3,960 | 5,260 / 5,313 |
| 14° | 5,347 | 2,901 | 5,347 / 5,347 |
| 20° | 5,347 | 580 | 5,347 / 5,347 |

At 10° the pair had median projected widths of 87, 130 and 261 px at 720p, Full HD and UHD. The centered 3840-wide 65° camera had a median width of 37 px. The square 3840-wide fisheye had 15 px. These estimates assume complete optical sampling without terrain occlusion, blur or weather. The 180 px count is a planning reference. Only the original recordings have measured recognition outcomes. All denominators are limited to the preselected portions of these flights.

## Sampling a 30 Hz camera under a fixed compute budget

Run `python -m airwatch.rate_replay NativePair811 Rate811` to check the native replay and inputs. Append `--execute` to run 80 serial passes. The Full HD guarded 30 Hz observations from the native comparison serve as the control. Each new pass starts an independent tracker and processes only the selected exposures from the original 30 Hz recordings. The tracker receives the original elapsed times. The experiment isolates sampling effects by keeping the schedule independent of machine load. For wall-clock delivery and queue behavior see [paced playback](#paced-playback).

| Schedule | Keep from each source block | Exposures per 18 s clip | Longest interval |
|---|---|---:|---:|
| Regular 10 Hz | First of three | 180 | 100 ms |
| Regular 15 Hz | First of two | 270 | 66.7 ms |
| Bursty 15 Hz average | First six of twelve | 270 | 233.3 ms |
| Periodic 24 Hz average | First four of five | 432 | 66.7 ms |

After completion, run `python -m airwatch.rate_audit NativePair811 Rate811`. The coverage table counts skipped exposures separately from misses and abstentions. The effects table compares each schedule with the control on shared ticks only. It also compares the two 15 Hz schedules directly. Bearing statistics require a matched detection in both replays. Timing reports analysis milliseconds per scene second and counts frames that exceeded either the full-rate budget or the interval to the next selected exposure. The final interval ends at the clip boundary. Decoding and display are excluded. The longest gap without a correct primary decision counts skipped exposures and resets at every cut.

**Regular spacing matters at 15 Hz.** Both schedules used about 286 ms of analysis per second of video. At the 2,700 shared primary exposures, the bursty schedule lost 216 correct decisions and gained 29 compared with evenly spaced updates. Its paired bearing error at p95 rose from 0.03207° to 0.03332°. The [matched comparisons](metrics/rate_811/effects.csv) also show that 24 Hz preserved most of the full-rate result at the ticks it processed. It gained 107 correct calls and lost 103 there, with p95 bearing error increasing from 0.03021° to 0.03075°.

| Full HD schedule | Analyzed of 10,800 | Primary correct | Wrong | Missed | Withheld | Secondary correct / processed projections | Analysis ms per second |
|---|---:|---:|---:|---:|---:|---:|---:|
| 30 Hz | 10,800 | 9,437 | 0 | 184 | 1,179 | 2,944 / 8,310 | 571 |
| Periodic 24 Hz | 8,640 | 7,545 | 0 | 182 | 913 | 2,333 / 6,655 | 463 |
| Regular 15 Hz | 5,400 | 4,679 | 0 | 168 | 553 | 1,445 / 4,160 | 286 |
| Bursty 15 Hz | 5,400 | 4,277 | 1 | 249 | 873 | 1,432 / 4,180 | 285 |
| Regular 10 Hz | 3,600 | 3,004 | 0 | 178 | 418 | 925 / 2,770 | 187 |

The [coverage counts](metrics/rate_811/coverage.csv) give no credit for skipped ticks. The bursty run labeled a white departing DA62 as DA42 once. It also produced seven calls near partial aircraft at the edge and one unexplained call. The 24 Hz schedule had two edge calls. These [exceptions](metrics/rate_811/errors.csv) are separate from fully projected secondary labels. At 15 Hz, regularly spaced updates finished before the next scheduled tick on every analyzed frame. At 24 Hz, seven updates ran over their interval. Use 30 Hz where delivery allows it and evaluate regular 15 Hz when compute is limited. The [timings](metrics/rate_811/timing.csv) cover serial offline recognition on this Windows laptop under variable load. Live camera queues need a separate measurement.

### Paced 4K after training

**The laptop nearly kept pace with a saved 4K30 departure after training finished.** This is one 18-second heavy-rain blue DA42 recording at 3840 × 2160. The joint UHD analyzer searches at reduced resolution and uses native image detail for anchor and silhouette estimates. Its settings differ from the Full HD guarded comparison. The [live capture test](#compact-uhd-transfer) delivered 23.40 fps at 108.37 ms p95 age. These file measurements exclude rendering, transport and display.

The [unpaced repeats](metrics/uhd_serial_811/throughput.csv) decoded one frame ahead and ran at 55.09–65.03 fps. All four reproduced the full observation digest from the earlier, slower replay under concurrent workloads. This comparison cannot attribute the entire difference to training load. Each run classified 404 exposures correctly with 116 withheld labels, 20 misses and no wrong types.

The [paced repeats](metrics/uhd_serial_811/paced.csv) scheduled one exposure every 33.33 ms and included serial decoding and inference in the deadline. In all four runs the first frame was already stale after the initial decoder grab. Each run processed the remaining 539 exposures and returned 407 correct primary labels with 114 withheld, 18 misses and no wrong labels. Skipping an exposure changes the motion history, so the unpaced and paced decisions need not match. The last column excludes correct decisions that arrived after the deadline.

| Run | Group detector windows | Frame age p95 | Late decisions | Correct and on time / 540 |
|---|---|---:|---:|---:|
| 1 | No | 29.90 ms | 6 | 404 |
| 2 | Yes | 29.25 ms | 7 | 404 |
| 3 | Yes | 29.64 ms | 14 | 395 |
| 4 | No | 30.05 ms | 9 | 403 |

Run `python -m airwatch.uhd_pipeline UHDSerial811 --grouped-vs UHDPipeline811`, then `python -m airwatch.uhd_paced UHDPacedSerial811`. Both use two decoder threads and one OpenCV thread. The paced timer starts after opening the recording. The unpaced throughput includes open and close. Both exclude loading weights. Do not extrapolate this one-file result to a six-camera system or a sustained outdoor session.

## Color conversion and local contrast

**Keep the original grayscale conversion as the development default.** Removing the channel weights slightly improved matched bearing precision, but fewer exposures were correctly typed across all five finishes. Adding local contrast produced new errors in both directions between the Diamonds. The [control replay](metrics/contrast_811/control.csv) reproduced all 10,800 native guarded observation records exactly, excluding timing.

| Conversion | Primary correct | Wrong | Withheld | Missed | All finishes correct | Bearing p95 | CPU p95 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Weighted grayscale | 9,437 | 0 | 1,179 | 184 | 1,348 | 0.030215° | 24.14 ms |
| Channel midrange | 9,411 | 0 | 1,198 | 191 | 1,301 | 0.029265° | 25.57 ms |
| Weighted + local contrast | 8,836 | 84 | 1,699 | 181 | 1,207 | 0.031595° | 27.58 ms |
| Midrange + local contrast | 8,819 | 88 | 1,692 | 201 | 1,165 | 0.030452° | 28.59 ms |

[Primary counts](metrics/contrast_811/quality.csv) cover 10,800 exposures. [All finishes correct](metrics/contrast_811/stability.csv) requires correct answers on the same tick across five recordings, giving 2,160 opportunities. Bearing errors use the 10,588 shared localizations. [CPU p95](metrics/contrast_811/timing.csv) includes conversion. With channel midrange, the blue finish changed 563 labels against stock while a [second stock render](metrics/contrast_811/paint.csv) changed 63. Channel symmetry alone cannot ensure livery independence.

[Local contrast on weighted grayscale](metrics/contrast_811/effects.csv) gained 84 correct answers and lost 685. All 84 wrong primary calls labeled a blue DA42 as DA62. With midrange plus local contrast, 80 wrong primary calls involved a white DA62 labeled DA42 and eight occurred on the repeated stock render. The [error ledger](metrics/contrast_811/errors.csv) includes secondary and unassigned calls.

This four-way development experiment uses the same 20 native Full HD heavy-rain Diamond recordings and guarded settings as the [resolution comparison](#native-resolution-and-release-settings). Run `python -m airwatch.contrast_replay Contrast811` to check inputs, then append `--execute` to run 80 CPU passes. Each group of four uses a new tracking history per treatment. The order balances the starting position across clips.

The first factor is the monochrome image passed to motion detection and recognition. The control uses OpenCV's standard weighted grayscale conversion. The alternative averages the minimum and maximum channel values at each pixel. This gives identical values under any permutation of red, green and blue. It can still respond to changes in brightness, saturation, shadows, material and compression. The second factor switches contrast-limited adaptive histogram equalization on or off with a clip limit of 1.5 over a 12 × 8 grid. Each treatment operates on every active pixel, without paint masks, aircraft locations or a feed.

The output records filtering time separately because the initial grayscale conversion moved outside the analyzer. Compare the **sum** of filtering and inference for each exposure with the 30 Hz budget. Repeating the original conversion also provides a check that the new timing boundary preserves the control's visual observations.

After both runs complete, execute `python -m airwatch.contrast_audit Contrast811 --control NativePair811`. The control table counts changes to canonical observations and changes to ordered track and label pairs separately. The effects table changes one factor at a time while holding the other fixed. Gains and losses refer to correct typing on the same exposures. New and removed errors count transitions into and out of wrong labels, including changes to abstention.

The stability table counts ticks correctly typed in **all five** recordings of each maneuver. Its common controls are the ticks where both stock renders were correct under all four treatments. The three color outcomes together cover three times that number. The paint table also gives the individual treatment's own stock controls. The narrower common set avoids crediting a treatment for dropping difficult examples from its controls.

## Camera vibration and stabilization

**Stabilize the phone before relying on motion detection.** Synthetic vibration cut correct primary labels from 9,194 to 1,456 out of 10,800 exposures. Both image stabilizers recovered most of the lost coverage. Sparse optical flow left less residual movement and consumed less CPU time. Phase correlation returned 58 more correct primary labels. Both methods made more wrong calls than the steady camera.

| Camera | Correct | Wrong | Withheld | Missed | Center movement p95 | Bearing error p95 | CPU p95 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Steady | 9,194 | 71 | 1,342 | 193 | 0 px | 0.032824° | 16.73 ms |
| Vibrating | 1,456 | 840 | 1,567 | 6,937 | 9.707 px | 0.068776° | 16.73 ms |
| Phase correlation | 9,189 | 133 | 1,269 | 209 | 0.236 px | 0.032796° | 24.08 ms |
| Optical flow | 9,131 | 130 | 1,299 | 240 | 0.068 px | 0.032562° | 20.75 ms |

[Primary counts](metrics/mount_811/coverage.csv) use every exposure. Only 3,859 primary exposures were localized by all four methods for [paired bearing errors](metrics/mount_811/paired.csv). This small subset favors easier exposures. [CPU measurements](metrics/mount_811/timing.csv) include both registration and analysis. Optical flow exceeded 33.33 ms on five frames and phase correlation on four. Neither rejected a correction in this particular motion test. The [failure ledger](metrics/mount_811/errors.csv) preserves wrong and unmatched calls. These tests support a rigid mount and a registration check for the phone pilot. They do not establish handheld performance.

Run `python -m airwatch.mount_replay Mount811` to validate the 20 Full HD heavy-rain Diamond captures. Append `--execute` for the 80 serial CPU replays. The guarded pipeline uses the same 1280 × 720 nominal calibration for all four treatments within each shot.

* The steady control samples an inset detail view at 75% of the source focal length in pixels.
* The moving control adds synthetic camera-local yaw (0.032° at 1.7 Hz plus 0.013° at 4.1 Hz) and pitch (0.022° at 2.3 Hz plus 0.008° at 5.3 Hz). Each sine starts at zero.
* Phase correlation and sparse Lucas–Kanade optical flow each estimate a translation from the moving image to the first exposure. Both work on half-resolution grayscale pixels. Rejected estimates leave the nominal crop in place.

The source ray map checks the full 1312 × 752 image before each exposure. A 16-pixel margin on every side lets the crop move without introducing artificial borders. The tracker sees only the final crop and the scene clock. Registration and recognition have separate timers. Synthetic sensor generation is measured separately. The motion waveform is a controlled stress test. It omits shutter blur, rolling readout and translation of the optical center. Real phone calibration and mount measurements are still needed.

To recreate the 15-second split-screen demonstration after auditing, use `python -m airwatch.mount_demo Mount811 MountDemo811` with Pillow and FFmpeg available. The local video is `Results/Recognition/weather/MountDemo811/KDAB_Mount_Comparison.mp4`. Three selected five-second examples illustrate detection recovery, a DA62 misclassification and withheld labels on a blue DA42. Each pair uses the same simulated exposure and fixed crop. The colored brackets come from saved observations associated with the primary aircraft during scoring. The graphs show center displacement on a shared scale. Counts restart at each cut and describe only the selected excerpts.

After completion, run `python -m airwatch.mount_audit Mount811` once. The audit projects each aircraft hull through the actual moving camera and recorded crop offset at every exposure. It keeps the tracker's nominal bearing estimates unchanged so the angular error includes residual mount movement. The paired table uses shared projections, and its paired angular percentiles additionally require localization by all four treatments. Gains and losses count changes relative to the steady control. The timing table reports the displacement at the image center and the largest displacement among the center and four corners in nominal pixels. Total milliseconds and the 30 Hz budget count combine registration and analysis on each frame. They exclude decoding and synthetic image generation.

### Rolling readout during vibration

Longer sensor scans increased registration error. Each trial used the same eight heavy-rain clips, covering both Diamonds on departure and landing with the stock and blue finishes. The virtual camera reads the 1,312 × 752 sensor from top to bottom and uses the same optical-flow translation correction and 1,280 × 720 output. The scene stays frozen at the exposure midpoint while the mount rotates between rows. This isolates camera vibration. It omits motion of the aircraft within a frame, exposure blur, lens stabilization and phone processing.

| Readout | Worst of center and four corners, p95 | Corrections rejected | Primary correct / 4,320 | Missed | Withheld | Secondary correct / 2,498 | Registration + analysis p95 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0 ms | 0.08 px | 0 | 3,448 | 116 | 756 | 1,092 | 23.32 ms |
| 8 ms | 0.96 px | 0 | 3,444 | 120 | 756 | 1,087 | 23.87 ms |
| 24 ms | 3.29 px | 194 | 3,388 | 229 | 703 | 1,001 | 23.07 ms |

The [coverage audit](metrics/row_811/coverage.csv) found zero wrong types among associated projections, with one, two and three [unexplained calls](metrics/row_811/errors.csv) respectively. Across the 4,085 primary exposures located in all three trials, [bearing error p95](metrics/row_811/paired.csv) fell slightly from 0.03108° to 0.02968° at 24 ms. On the 993 shared secondary detections it rose from 0.02309° to 0.02868°. The lower primary error on the common subset accompanied 113 additional misses overall. The [timings](metrics/row_811/timing.csv) exclude capture, decoding and simulation of the sensor.

Run `python -m airwatch.row_replay Row811 --execute` then `python -m airwatch.row_audit Row811`. The evaluator solves the exposure row separately for each projected hull point and accounts for the measured stabilization shift. The recognizer receives only the corrected image, nominal lens and frame clock.

#### Correcting row-dependent motion

**On the 24 ms synthetic scan, accounting for row motion reduced primary misses from 229 to 102.** A translation-only stabilizer can keep the center steady while the rest of the image moves. The [new comparison](metrics/row_flow_811/coverage.csv) fits horizontal and vertical displacement as linear functions of the reference image row. It trims inconsistent feature tracks and limits the correction to the measured sensor margin. The relative version aligns to the first frame, which already has rolling distortion. The calibrated version also estimates first-frame distortion from the center shift over the first interval and the known readout duration. Both work forward in time. Neither sees the simulated mount trajectory.

| Method | Rejected | Worst residual p95 | Primary correct | Missed | Withheld | Secondary correct | Registration + analysis p95 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Translation | 194 | 3.29 px | 3,388 | 229 | 703 | 1,001 | 23.07 ms |
| Relative row fit | 0 | 2.58 px | 3,403 | 91 | 826 | 1,068 | 25.18 ms |
| Row fit with readout time | 0 | 0.44 px | 3,429 | 102 | 789 | 1,078 | 22.64 ms |

Compared with translation alone, the calibrated version gained 227 primary calls and lost 186 across 4,320 exposures. It gained 104 secondary calls and lost 27 across 2,498 opportunities. All matched calls were correct, with [one unexplained call](metrics/row_flow_811/errors.csv) for the calibrated version. Bearing accuracy did not improve uniformly. On [matched detections](metrics/row_flow_811/paired.csv), secondary bearing error p95 improved from 0.02848° to 0.02298° while primary p95 increased from 0.02973° to 0.03078°. The [Windows timings](metrics/row_flow_811/timing.csv) came from separate passes under different loads.

Run `python -m airwatch.row_flow_replay Row811 Flow811 --execute` and `python -m airwatch.row_flow_audit Row811 Flow811`. The archived translation control reproduced every coverage and timing row from the earlier 24 ms trial. The readout-aware estimate assumes that the first interval represents initial velocity. Check multiple first-frame phases, sensor scan directions and real camera motion before using it outside this development probe.

## Native resolution and release settings

**Full HD improved primary recognition for both methods in simulated heavy rain.** Guarded gained 712 correct primary labels and lost 119 compared with 720p, a net increase of 593 over 10,800 exposures (+5.49 percentage points). Its 90 wrong primary calls at 720p all came from a single blue DA42 landing labeled DA62. There were no wrong primary calls at Full HD in these development clips. The comparison is separate from the held-out weather trial.

| Native view | Setting | Correct | Wrong | Withheld | Missed | Bearing p95 | CPU p95 | Over 33.33 ms |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 720p | Rank | 8,813 | 0 | 1,708 | 279 | 0.026975° | 13.57 ms | 0 |
| Full HD | Rank | 9,258 | 0 | 1,351 | 191 | 0.023197° | 19.48 ms | 2 |
| 720p | Guarded | 8,844 | 90 | 1,585 | 281 | 0.031412° | 17.16 ms | 2 |
| Full HD | Guarded | 9,437 | 0 | 1,179 | 184 | 0.030215° | 23.05 ms | 5 |

[Bearing errors](metrics/native_pair_811/paired.csv) use 10,482 primary exposures located by all four settings. [Windows analysis times](metrics/native_pair_811/timing.csv) include concurrent background work. Full HD rank was faster and more precise in bearing. Full HD guarded typed 179 more primary exposures correctly and [2,944 of 8,310 secondary projections](metrics/native_pair_811/coverage.csv) compared with rank's 487. Of the 2,944 correct secondary calls, [2,392 were C172P and just 36 were DA62](metrics/native_pair_811/confusion.csv). Unassigned calls are listed in the [error ledger](metrics/native_pair_811/errors.csv).

**Paint sensitivity remains substantial.** In the [Full HD guarded comparison](metrics/native_pair_811/paint.csv), labels changed on 37 of 2,160 ticks between the two stock renders. Against the first stock render, the blue version changed 530 labels, white 177 and red 59. On the 2,022 ticks where both stock renders were correct, blue retained 1,513 correct labels, withheld 502 and missed seven. More pixels reduced the losses without eliminating the dependence on appearance.

This development comparison crosses two native detail apertures (1280 × 720 and 1920 × 1080) with the rank and guarded release settings. Both process the original grid and scale decision gates to the same reference width. Each DA42 and DA62 landing and departure uses stock, white, blue, red and a second stock capture in simulated heavy rain. The stock repeat measures run variation. These are 20 paired scenes with 540 exposures apiece, including repeated views of the same flight paths.

Run `python -m airwatch.native_pair NativePair811` to validate the 40 local stepped captures, then append `--execute` to record 80 serial CPU replays. Each starts a new tracker. A balanced order places each setting first five times. Resume with the same command after an interruption. The runner checks the original source hashes, software, camera rays, scene times, weights and previous records. Only completed comparisons should be scored. The sealed weather comparison remains separate.

Track aircraft typing and abstention over all projected exposures. Compare angular precision on exposures localized by all four settings. Measure analysis time separately from rendering and decoding. The older 720p capture transferred an atlas and Full HD transferred one eye, so differences in delivery rate here cannot isolate resolution cost. Both used a 1024-pixel cube source and 2048 moving samples across the detail view.

After all 80 replays finish, run `python -m airwatch.native_pair_audit NativePair811` once. The audit verifies the saved observation checksums before loading the simulated reference fleet. Tables in `Results/Recognition/weather/NativePair811/audit` use the following denominators.

* **coverage** counts every complete projection within each view. Partial edge and unassigned calls are separate in **timing**. A projection can still be occluded.
* **paired** counts only projections shared by the four settings. Its paired angle columns require localization by all four. Gains and losses are changes in correct typing relative to 720p with the same method.
* **paint** compares each finish with stock. Type changes include gaining or losing a label. State changes also count switching between a miss and abstention. The kept, wrong, missed and abstained columns cover only ticks where both stock runs returned the correct type. This checks sensitivity to the rendered treatments and repeated captures. It cannot establish independence from every real livery.
* **confusion** includes assigned type calls. **errors** retains individual wrong and unassigned calls, with the match category, frame and track for review.

### Position and orientation from a single detail camera

**Full HD rank gave the smallest matched position errors. Full HD guarded produced more estimates.** Run `python -m airwatch.native_pose NativePair811 NativePose811` after the native replays. This analysis uses stored observations. Range comes from estimated image width and the wingspan of the reported aircraft under a near-frontal viewing assumption. Wrong classifications remain in the analysis. These clips supply neither known runway alignment nor report data to recognition.

The [matched pose estimates](metrics/native_pose_811/accuracy.csv) cover 8,150 of 10,800 primary exposures with estimates from all four methods. The first numeric column gives [availability](metrics/native_pose_811/coverage.csv) over all exposures. The remaining columns show absolute error on the shared subset. Horizontal distance uses the east and north components. Height is local vertical position relative to the simulated reference. The evaluator wraps angle differences across 360°.

| Setting | Poses available | Median range error | Horizontal p50 / p95 | Height p95 | Heading p95 | Pitch p95 | Roll p95 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 720p rank | 8,813 | 3.41% | 40.9 / 105.5 m | 1.65 m | 4.59° | 3.15° | 0.88° |
| Full HD rank | 9,258 | 2.09% | 24.4 / 70.2 m | 1.08 m | 3.83° | 2.92° | 0.84° |
| 720p guarded | 8,934 | 4.70% | 56.7 / 143.2 m | 2.24 m | 6.87° | 3.25° | 1.10° |
| Full HD guarded | 9,437 | 3.45% | 42.1 / 100.9 m | 1.56 m | 6.26° | 3.03° | 1.06° |

The lowest matched horizontal p95 still exceeds 70 m. At Full HD rank it reached 90.3 m on DA42 departures. In the guarded runs the longest gap without a pose lasted 461 frames at 720p and 211 frames at Full HD, about 15.4 and 7.0 seconds at 30 Hz. Both involved the blue DA42. Matching filters out difficult gaps, so the accuracy file also reports every available estimate and the wrong-type subset. No speed or climb estimate was issued by this configuration. Real camera alignment, distance and timing checks remain necessary before interpreting discrepancies against a flight feed.

### Speed and vertical rate on saved tracks

**Wingspan alone gave unreliable ground speed.** A separate experiment projected each observed ray onto the vertical plane through runway 07R. Both Diamond flights follow that runway in the simulation, so this supplies useful prior information. The result depends on being near the assumed centerline. It cannot independently verify lateral deviations or general flight speed.

Run `python -m airwatch.velocity_audit NativePair811 Velocity811`. The estimator processes only the current and past visual observations by track ID. It resets after a change of reported type or a gap longer than 0.25 s. Each robust linear fit needs eight samples spanning at least 80% of its window. The original speed, climb and scatter limits from the centerline estimator determine acceptance. Only after estimation does the evaluator associate tracks and calculate reference velocities from consecutive scene positions. Each run has 10,780 primary opportunities after leaving out the initial exposure of each clip.

| Full HD guarded | Window | Accepted | Ground speed error p50 / p95 | Vertical rate error p95 |
|---|---:|---:|---:|---:|
| Wingspan | 1.5 s | 7,589 | 19.16 / 64.10 m/s | 1.48 m/s |
| Wingspan | 4.5 s | 1,564 | 17.46 / 29.15 m/s | 1.80 m/s |
| Assumed 07R | 1.5 s | 8,648 | 0.82 / 2.34 m/s | 0.69 m/s |
| Assumed 07R | 4.5 s | 7,070 | 2.02 / 4.33 m/s | 2.04 m/s |

These percentiles cover [each variant's accepted estimates](metrics/velocity_811/coverage.csv). Just 356 exposures were accepted by all 16 settings, including 263 from DA62 landings. On that [matched subset](metrics/velocity_811/accuracy.csv), Full HD guarded at 1.5 seconds gave median absolute speed errors of 15.39 m/s from wingspan and 0.64 m/s with the centerline. [Processing both windows](metrics/velocity_811/timing.csv) added 0.36–0.73 ms at p95 per geometry source across all observed tracks in a frame. This remains an offline diagnostic. The live configuration is unchanged.

### Sensitivity to camera and runway alignment

**A small lateral error can dominate the estimated position.** The following controlled changes reuse the same Full HD guarded observations and 1.5 s fits. All 19 cases share 9,437 position estimates from 10,800 projected exposures and 8,648 accepted rates from 10,780 opportunities. Each interval below spans the results from the two signs of a single change. These are absolute p95 errors.

| Change to the assumed geometry | Horizontal | Vertical | Ground speed |
|---|---:|---:|---:|
| Nominal 07R alignment | 3.10 m | 0.27 m | 2.34 m/s |
| Line displaced ±2 m | 13.92–15.07 m | 0.29–0.43 m | 2.38–2.45 m/s |
| Line displaced ±5 m | 34.81–35.04 m | 0.52–0.70 m | 2.64–2.80 m/s |
| Line displaced ±10 m | 69.33–69.90 m | 0.95–1.14 m | 3.43–3.50 m/s |
| Yaw ±0.05° | 9.20–10.27 m | 0.24–0.35 m | 2.39–2.47 m/s |
| Pitch ±0.05° | 3.10 m | 1.38–1.39 m | 2.34 m/s |

Run `python -m airwatch.line_sensitivity NativePair811 Line811`. The [position table](metrics/line_811/position.csv) and [rate table](metrics/line_811/velocity.csv) also cover ±0.02° and ±0.10° rotations, split by aircraft and maneuver. Positive line displacement is to the left along runway 07R. Positive yaw rotates clockwise about local up. Positive pitch raises the optical axis about camera right. This reinterprets saved rays under alternate geometry. It leaves the simulated flight and recorded pixels unchanged. A real offset flight could also change the projected shape or leave the aperture.

## Full HD on-demand processing across 20 paint clips

The [matched comparison](metrics/demand_hd_summary_811.csv) covers the two Diamonds, two flight phases and five rendered finishes including a stock repeat. The long-history backup ran only on selected observations. On 10,800 primary exposures it returned 9,437 correct, 184 missed, 1,179 withheld and zero wrong calls. Of 8,310 secondary projections it returned 2,944 correct, 5,027 missed, 339 withheld and zero wrong calls. An independent fleet audit counted no unmatched, duplicate or edge type calls.

Against evaluating both histories, selective processing gained 113 primary calls, lost 42 and lost four secondary calls. The [individual clips](metrics/demand_hd_clips_811.csv) show a 71-call gain on the white DA62 landing and a 37-call loss on the blue DA42 departure. The selective result on that departure was only 289 correct of 540. The blue DA42 landing returned 262 of 540. The aggregate gain does not establish paint invariance.

The [Windows CPU measurements](metrics/demand_hd_timing_811.csv) had per-clip p95 processing times of 21.52–29.00 ms. A total of 27 frames took longer than 33.33 ms. Rendering, transport and decoding are excluded. These are concurrent laptop runs. Use `python -m airwatch.demand_delta DemandPaintDelta811 SlowSearchHD811 SlowHD811 DemandHD811` to compare the saved streams and `python -m airwatch.paint_fleet DemandPaintFleet811 DemandHD811` to check assignments.

## Image detail at a fixed field of view

Run `python -m airwatch.detail_loss DetailLoss811` to compare the same 20 stepped Full HD Diamond films at 30 Hz. The four treatments are the original image, area reduction to 1280 × 720 or 960 × 540 with bilinear restoration, and a 9 × 9 Gaussian with 1.2 px sigma. The calibration, six-second rank configuration, detector weights and output pixel grid stay fixed. These filtered movies isolate sensitivity to fine image structure. Native sensor benchmarks address the separate question of capturing at another resolution.

The first clip uses a blue DA62 landing. The order rotates after each clip and each treatment starts with an empty tracker. Use `--limit 1` for a smoke test and rerun without the limit to finish. Resume verifies the original recordings, model and source hashes and previous observation records. Check the completed receipt before reporting totals. The summary pairs angular error on the intersection of all four localization sets. Analysis and filter times are recorded separately. Keep the original-input outcomes and all mistakes in the comparison.

### Results across all 80 replays

The [full comparison](metrics/loss_summary_811.csv) uses 10,800 primary exposures per treatment from the same 20 recordings. The paired angular p95 uses 10,514 exposures localized under all four treatments. Secondary correct calls use a separate denominator of 8,310 projected aircraft instances. These labels come from the six-second rank method.

| Treatment | Correct | Wrong | Withheld | Missed | Paired p95 | Secondary correct |
|---|---:|---:|---:|---:|---:|---:|
| Original Full HD | 9,258 | 0 | 1,351 | 191 | 0.02321° | 500 |
| Reduced to 1280 then restored | 8,814 | 102 | 1,642 | 242 | 0.02391° | 82 |
| Reduced to 960 then restored | 7,845 | 164 | 2,550 | 241 | 0.02473° | 57 |
| Gaussian blur | 7,433 | 221 | 2,881 | 265 | 0.02587° | 24 |

The [487 primary mistakes](metrics/loss_errors_811.csv) were all DA62 departures labeled DA42. White accounted for 417, red for 70. The three treatments reuse the same frames. These counts represent repeated decisions on two passes. The original had withheld 486 of those decisions and correctly classified one. With Gaussian blur the white departure produced 165 consecutive incorrect labels, lasting about 5.5 seconds. Across treatments 175 errors occurred at a track age of at least three seconds. Simply delaying the first label by three seconds would leave those errors.

The [decision breakdown](metrics/loss_evidence_811.csv) shows 250 ordinary wrong calls, 180 retained and 57 sustained. Retention amplified the failure, but removing it alone cannot resolve the ordinary errors. The 1280 treatment gained 102 net correct DA62 landing calls and introduced 102 wrong DA62 departure calls. Keep the original images for analysis. Report rejection rates and accuracy separately by approach angle and finish.

No secondary assigned label was wrong. The original and 960 treatments each produced one unexplained label. The Gaussian treatment had one duplicate and one unexplained label. The [processing log](metrics/loss_timing_811.csv) includes concurrent laptop activity. Original-image per-clip p95 ranged from 15.84 to 168.76 ms. Timing varied strongly over the experiment. Avoid interpreting differences between treatments as algorithm speedups.

After the replay completes, run `python -m airwatch.detail_diagnosis DetailLoss811 DetailDiagnosis811` followed by `python -m airwatch.detail_verify DetailLoss811 DetailDiagnosis811 DetailVerify811`. The first checks all recording and observation hashes. The second reconciles the primary counts and verifies the stored tracks against the projected aircraft on every clip with incorrect labels.

### How much evidence should a track need?

Run `python -m airwatch.confidence_study DetailLoss811 ConfidenceSpread811` for the [label screens](metrics/confidence_spread_811.csv) and [per-clip counts](metrics/confidence_spread_clips_811.csv). These filters may withhold an existing type call. They cannot add a label, alter a pose or affect subsequent tracking. Each uses only past and current optical output. The three filtered versions of each film reuse 10,800 primary exposures, yielding 32,400 opportunities with 748 misses. The original column is separate and had no wrong assigned primary calls under any screen.

| Screen | Original correct | Filtered correct | Filtered wrong | Filtered withheld |
|---|---:|---:|---:|---:|
| Unchanged | 9,258 | 24,092 | 487 | 7,073 |
| Wait three seconds | 8,080 | 21,066 | 175 | 10,411 |
| Remove retained and sustained calls | 8,850 | 22,973 | 250 | 8,429 |
| Current score gap ≥0.30 | 6,980 | 18,123 | 98 | 13,431 |
| Current score gap ≥0.45 | 4,325 | 13,256 | 16 | 18,380 |
| Five strong calls at 0.30 | 8,288 | 21,030 | 400 | 10,222 |
| Five strong calls at 0.45 | 5,798 | 15,449 | 304 | 15,899 |
| Five spaced calls at 0.30 | 5,963 | 13,800 | 0 | 17,852 |
| Five spaced calls at 0.45 | 3,846 | 9,610 | 0 | 22,042 |

Strong evidence means a direct ordinary call whose leading score exceeds the runner-up by at least the specified gap. Five such calls must occur within six seconds with a stable leader. History resets after a gap longer than 150 ms, a change in leader or a clutter flag. The spaced version accepts at most one supporting observation per half second. This avoids counting five adjacent frames as sustained evidence.

Consecutive strong calls were common during errors. Spacing at 0.30 suppressed all 487 observed mistakes but also cost 10,292 correct answers and every one of the 163 correct secondary calls in the filtered replays. On these data it is too costly for general use. These comparisons followed inspection of the development failures. Keep the existing candidate unchanged. Repeat the same rules on the fixed camera outputs with `python -m airwatch.confidence_study FixedReplay811 FixedConfidence811 --fixed`.

### Why the two blue landings respond differently

Run `python -m airwatch.detail_diagnosis DetailLoss811 DetailBlue811 --blue-only` once the four blue clips have all four treatments. This [interim diagnosis](metrics/detail_blue_811.csv) uses only verified blue records. For all finishes, omit the flag and use a fresh destination after completion. The signed gap is the known target score minus the strongest alternative. Only the evaluator uses the target. The median change uses differences on exposures with scores under both treatments.

| Blue landing, 540 exposures each | Correct | Wrong | Missed | Withheld | Median change in signed gap |
|---|---:|---:|---:|---:|---:|
| DA42 original | 316 | 0 | 9 | 215 | 0 |
| DA42 reduced to 1280 | 71 | 0 | 9 | 460 | −0.0195 |
| DA42 reduced to 960 | 0 | 0 | 9 | 531 | −0.0378 |
| DA42 Gaussian | 0 | 0 | 11 | 529 | −0.0381 |
| DA62 original | 454 | 0 | 9 | 77 | 0 |
| DA62 reduced to 1280 | 521 | 0 | 11 | 8 | +0.0771 |
| DA62 reduced to 960 | 523 | 0 | 9 | 8 | +0.0678 |
| DA62 Gaussian | 516 | 0 | 9 | 15 | +0.0898 |

At 960 the DA42 remained the leading candidate on all 528 exposures with scores. Of the 316 previously correct calls, two lost their leader, 114 retained a gap below 0.10 and 200 retained a gap from 0.10 to below 0.18. The ordinary release requires 0.18. The relaxed path requires earlier strong answers, which never arrived on this pass. The DA62 gained 70 calls and lost one. Its stronger score separation coincided with a median 1.76 px center shift, so this experiment cannot isolate crop alignment from segmentation or shape classification.

The effect also depends on maneuver. On the blue DA62 departure the same 960 treatment reduced correct answers from 358 to 316. Keep the unfiltered input and the existing thresholds while evaluating the other finishes. A suppressed label still provides a bearing when localization succeeds.

## Replication with a third segmentation training

The three-second rule requires unanimous published types for the first three seconds of a track. Afterward it requires every provisional leader to agree and at least one published type. The first two trainings informed the rule. Seed 813 repeats it on the same development flights with a different training initialization and minibatch sequence. This tests sensitivity to training, with no independent flights added.

The [vote audit](metrics/vote_repeat_813.csv) checks 66 combinations against the per-clip counts, individual model outputs and bounds on simultaneous correct calls. Each row below covers 10,800 primary exposures. The final column requires a correct type at the same instant on stock, white, blue, red and a second stock render, out of 2,160 instants.

| Seeds | Control correct | Contour correct | Correct across all finishes, control / contour |
|---|---:|---:|---:|
| 811 + 812 | 9,437 | 9,286 | 1,527 / 1,402 |
| 811 + 813 | 9,363 | 9,452 | 1,525 / 1,466 |
| 812 + 813 | 8,974 | 9,073 | 1,304 / 1,249 |
| 811 + 812 + 813 | 9,435 | 9,351 | 1,544 / 1,443 |

All eight combinations missed 191 primary exposures and made zero incorrect assigned primary calls. Each also produced one unexplained type call. The three-seed control withheld 1,174 primary labels, returned just 479 correct on 8,310 secondary projections and made one edge call. It changed decisions on 636 of 6,480 paint substitutions and 47 of 2,160 stock repeats, including switches between a label and no answer. Its weakest clip was the red DA62 departure at 363 of 540. The three-seed contour vote reached only 292 of 540 on the blue DA42 departure. These are offline decisions. No ensemble latency or updated position is implied.

In the [paired training comparison](metrics/contour_summary_813.csv), the contour loss improved DA62 landing coverage by 100 to 165 calls across all three seeds. It lost 86 to 190 DA42 departure calls in every seed. The DA62 departure delta ranged from −155 to +458. See the [individual counts](metrics/contour_seeds_813.csv). Keep both methods in comparisons.

The [seed 813 margin repeat](metrics/low_gap_repeat_813.csv) compared the fixed 0.05 and 0.10 floors. Requiring five strong earlier calls with at least a 0.30 score gap, the lower floor added 302 control and 114 contour primary calls on the paint recordings, and 24 and 73 in heavy rain. Neither added a wrong type in these runs. Heavy rain still had five incorrect secondary control calls and three contour errors. Earlier failures on other seeds still argue against changing the default.

Use `python -m airwatch.seed_votes` with the output name and `--seeds` for each row, respectively `SeedStart812`, `SeedStartA813`, `SeedStartB813` and `SeedStartAll813`. Then run `python -m airwatch.replicate_votes VoteRepeat813` and `python -m airwatch.contour_stability PairedSeeds813 --seeds 811 812 813`. For each of Control and Contour, run `python -m airwatch.low_gap GapControl813 --weather Pair813ControlWeather --paint Pair813ControlDeparture Pair813ControlLand` and repeat under a new output name with `--prior-gap 0.30`.

## Calibration sensitivity on the same exposures

`python -m airwatch.lens_sensitivity LensReview811` pairs the native 720p and Full HD images of five finishes for each of three maneuvers. These are DA42 and DA62 landings and the DA62 departure. The matched 720p run uses TrafficStep811 and the Full HD runs use HDLand811 and FullHDStep811. This earlier six-second rank configuration predates the startup and retention policies. It includes all 8,100 time slots, of which 7,907 have a measured target bearing at both resolutions. There were 189 misses at 720p and 133 at Full HD.

The [calibration sweep](metrics/lens_sensitivity_811.csv) reconstructs the saved optical bearings from the measured pixel anchors and checks both the rays and angular residuals before applying one perturbation at a time. Each number below is a pooled 95th-percentile angular error in degrees for those same 7,907 pairs. Each two-value cell lists the negative then positive calibration offset. Pitch lifts the optical axis and roll lowers camera right. Pixel shifts move the principal point in image coordinates. These are errors in the assumed camera parameters with the image and classifications fixed.

| Parameter change | 720p | Full HD |
|---|---:|---:|
| Original calibration | 0.02401 | 0.02258 |
| Principal x ±3 px | 0.04243 / 0.02809 | 0.03028 / 0.02746 |
| Principal y ±3 px | 0.03807 / 0.02970 | 0.02773 / 0.02697 |
| Focal length ±1% | 0.03866 / 0.03788 | 0.04047 / 0.03438 |
| Pitch ±0.05° | 0.06537 / 0.05782 | 0.06118 / 0.05875 |
| Roll ±1° | 0.05726 / 0.06157 | 0.05749 / 0.06175 |

The [per-clip transitions](metrics/lens_clips_811.csv) count 5,959 correct at both resolutions, 559 gained and 281 lost by Full HD. On the common matches, 720p had 6,240 correct, five wrong and 1,662 withheld. Full HD had 6,518 correct, 43 wrong and 1,346 withheld. All [43 failures](metrics/lens_failures_811.csv) were DA62 departures labeled DA42 within frames 15–51. The white finish accounted for 37, blue for five and stock for one. All five 720p errors persisted. The other 38 Full HD errors came from 720p abstentions. The median or tail bearing error alone cannot identify that tradeoff.

## A single virtual lens for both Diamonds

The [aperture check](metrics/fixed_aperture_811.csv) compares three 960 × 540 outputs from the same Full HD stepped recordings. The first keeps the original zoom and aim. The second keeps the original aim but fixes the horizontal field at 5°. The third fixes both that field and a single sightline at 234.51° true and −0.70° elevation. The sightline was chosen to fit the overlapping areas of the four existing passes. This is an experiment in removing framing differences. It does not establish the best mounting angle for field use.

The projection maps each output pixel through the calibrated camera axes into the active recorded image. It rejects translated optical centers, extrapolation and any mapping that cannot guarantee at least one source pixel per output pixel in both directions. The minimum scale bound across the tested projections was 1.041. Bilinear interpolation, the original lens and the original rendering process can still affect apparent detail.

Run `python -m airwatch.fixed_views ViewPlan811` to check the source geometry and clocks across all 20 development clips. The stock trajectories give 540 fully projected outlines per original pass. The narrower centered aperture retains 1,568 of 2,160 across four passes. The single fixed aperture retains 1,718. Its DA62 departure contains 382 full outlines, 46 partial and 112 outside. These geometric counts concern the aircraft hull and cannot establish absence of occlusions.

Run `python -m airwatch.fixed_replay FixedReplay811` for the 60 visual replays. The order rotates between clips. Each starts with empty history and uses the six-second rank configuration. The program records independent optical estimates and measures analysis and reprojection separately. A restart checks source, model and observation hashes before reusing a completed record. Compare the common fully projected frames as well as total coverage over the complete recording.

After all 60 records are complete, run `python -m airwatch.fixed_audit FixedReplay811 FixedAudit811`. The auditor checks the run receipt, hashes and time sequence and projects the reference fleet independently into each calibrated view. It writes separate tables under `Results/Recognition/weather/FixedAudit811`.

* Use `coverage.csv` for the complete 540-frame pass. Each target instance is fully projected, partially projected or outside the aperture. Only full projections enter the missed, withheld, correct and wrong counts. For whole-pass coverage, divide correct by frames. Secondary counts use their own projection denominator.
* Use `paired.csv` for the same aircraft at the same instant, fully projected in all three views. The angular comparison uses the smaller intersection of successfully localized observations. Gains and losses use the resized original framing as the reference. Field-of-view losses are excluded from this table.
* Inspect `errors.csv` when generated for incorrect assigned labels and calls without a complete association. The separate `timing.csv` pools per-frame costs before taking percentiles. Its processing budget excludes the camera transformation and decoding.

The tracker sees each continuous film, including the time before the target fits. This preserves acquisition delays. Framing changes what the tracker previously saw, even in a later comparison restricted to common frames.

### Fixed camera results across 60 replays

The narrow views localized the aircraft more precisely but lost coverage. Each [complete pass comparison](metrics/fixed_coverage_811.csv) includes frames where the aircraft was clipped or outside the aperture. Only fully visible aircraft can count as correct, wrong, missed or withheld.

| Framing | Fully visible of 10,800 | Correct over whole pass | Wrong | Missed | Withheld |
|---|---:|---:|---:|---:|---:|
| Original aim and zoom | 10,800 | 8,742 (80.94%) | 104 | 420 | 1,534 |
| Original aim, 5° | 7,840 | 6,995 (64.77%) | 0 | 6 | 839 |
| Fixed aim, 5° | 8,590 | 7,099 (65.73%) | 124 | 92 | 1,275 |

On [6,450 shared full projections](metrics/fixed_paired_811.csv), the three views gave 5,847, 5,727 and 5,740 correct answers respectively. The fixed view made 64 wrong calls here. The other two made none. For the 6,415 observations localized in all three views, angular error at the 95th percentile fell from 0.023273° to 0.020004° and 0.019738°. A fixed 5° crop alone would sacrifice too much coverage. Keep wider acquisition and narrow detail views for separate evaluation.

Across the entire fixed view, 64 DA42 observations were called DA62 and 60 DA62 observations were called DA42. Another error occurred on secondary traffic. The audit counted 495 edge calls and two unexplained calls separately. A [three-second release delay](metrics/fixed_confidence_811.csv) left two primary errors and cost 833 correct primary answers. The spaced 0.30 rule removed all assigned errors here but lost 2,929 correct primary answers and all 98 correct secondary answers.

Under concurrent training, [analysis alone](metrics/fixed_timing_811.csv) took 9.98–10.62 ms at the median and 59.91–64.80 ms at the 95th percentile. The fixed view exceeded 33.33 ms on 1,341 frames. These replay timings include an interrupted session with verified completed clips reused on restart. They cannot establish sustained live throughput.

### Can a second crop confirm the aircraft type?

On the white DA62 departure, **both views agreed on the wrong type 60 times**. The same source pixels feed both analyzers, so agreement alone cannot establish an independent identification.

Run `python -m airwatch.view_support_audit FixedReplay811 ViewSupport811` after the fixed camera experiment. Each wider track keeps its own detection. A simultaneous narrow detection can support at most one wider track. The optical check requires a common camera position, a 5% border margin around the narrow box relative to its dimensions, apparent angular widths within a factor of 1.67 and a ray separation within 20% of the smaller estimated width. Ambiguous matches receive no support. Only subsequent scoring sees the reference fleet.

The [paired results](metrics/view_support_results_811.csv) cover 10,800 primary exposures in each row, including 420 missed detections. Veto withholds explicit disagreements. Confirmation requires two matching labels. Fill also accepts a single available label, including one from the narrow view when the wider view abstains.

| Detail view and rule | Correct | Wrong | Withheld | Secondary correct of 8,310 |
|---|---:|---:|---:|---:|
| Wider view alone | 8,742 | 104 | 1,534 | 459 |
| Centered 5° confirmation | 6,718 | 0 | 3,662 | 14 |
| Centered 5° fill | 8,850 | 104 | 1,426 | 459 |
| Fixed 5° veto | 8,732 | 104 | 1,544 | 459 |
| Fixed 5° confirmation | 6,544 | 60 | 3,776 | 79 |
| Fixed 5° fill | 9,097 | 145 | 1,138 | 469 |

The fixed pair had 8,318 matches with the same assigned reference, 28 without a complete reference and no verified cross-aircraft match. [Averaging the rays](metrics/view_support_angles_811.csv) reduced the 95th percentile angular error from 0.022273° to 0.019360° on 8,153 linked primary detections. On 46 secondary links with the centered crop, it increased from 0.033638° to 0.053415°. Each comparison uses its own matched subset.

Two runs reproduced the counts and angles. [Matching cost](metrics/view_support_timing_811.csv) stayed below 0.02 ms at the 95th percentile. Adding both saved analysis and reprojection times to that cost put over 4,300 frames per pair beyond 33.33 ms under concurrent workloads. This estimates serial cost. Live dual-camera timing and independent physical sensors remain untested. Keep this experiment separate from the selected single-view pipeline.

### Rehearsing the two release settings on development films

Use `python -m airwatch.development_pair ReleasePair811` to inspect the plan and `--execute` to run it. The input list comes exclusively from the ten WX_Heavy films. The command checks source and input fingerprints on restart, alternates the order of the two methods between films and starts each replay with an empty tracker. It uses the same model files and inference settings proposed for the sealed comparison. The development results stay under `Results/Recognition/weather/ReleasePair811`. The fleet audit requires all twenty completed estimates.

Run `python -m airwatch.landing_window ReleasePair811 LandingWindow814 811 812 813 814` to compare frames 188–209 of the DA62 landing with equally long windows immediately before and after it. For consistency with the original short-history runs, the window diagnostic scores the nearest detection strictly within a quarter of the projected target width. The full fleet audit separately enforces one-to-one associations. All labels are scored after inference. The diagnostic interval was selected from development errors, so success on it cannot establish generalization.

The [paired heavy-rain audit](metrics/release_pair_group_811.csv) found no wrong assigned labels, duplicate calls, edge calls or unexplained calls in either replay. Both used six seconds of history. The baseline uses the rank search. The candidate searches for slower motion and conditionally checks a second outline with a publication guard.

| Role | Setting | Projected | Correct | Withheld | Missed | Matched bearing p95 |
|---|---|---:|---:|---:|---:|---:|
| Primary | Rank | 5,347 | 4,980 | 276 | 91 | 0.032958° |
| Primary | Guarded | 5,347 | 5,027 | 234 | 86 | 0.030653° |
| Secondary | Rank | 2,216 | 41 | 438 | 1,737 | 0.054113° |
| Secondary | Guarded | 2,216 | 813 | 413 | 990 | 0.040163° |

Bearing comparisons use 5,254 matched primary and 476 matched secondary detections. The [transition counts](metrics/release_pair_transitions_811.csv) show 90 primary answers gained and 43 lost. Across both maneuvers the [DA62 primary count](metrics/release_pair_confusion_811.csv) rose from 832 to 872. On Windows the [analysis p95](metrics/release_pair_timing_811.csv) rose from 15.58 to 18.73 ms. Two guarded frames exceeded 33.33 ms. This excludes acquisition, decoding and rendering, with training in progress.

The [landing window](metrics/landing_window_814.csv) exposes a tradeoff. For all four seeds each of Balanced, Broad, Twin and Wide called DA42 on all 22 DA62 frames. Rank returned 13 correct labels and withheld nine. Guarded localized all 22 but withheld every label, including all 44 adjacent observations. Avoiding the misidentification still left a gap in type coverage. The secondary gains and overall primary results support taking the guarded configuration into the sealed comparison alongside rank.

### Time without an aircraft type

Run `python -m airwatch.release_continuity ReleasePair811 ReleaseGaps811`. Each [episode](metrics/release_episodes_811.csv) follows one aircraft while its outline stays fully inside the image. A projection loss or a clock gap over 100 ms starts a new episode. Timing uses scene timestamps after removing held exposures. A sustained answer is the fifth consecutive correct type. Recovery measures elapsed time between two correct answers separated by at least one missing, withheld or wrong answer. Leading and trailing losses are reported separately.

* Both methods reached a sustained correct type on [all ten primary passes](metrics/release_summary_811.csv). The median was 617 ms from first full projection. For the DA62 departure, guarded reached it at 1.85 s and rank at 2.85 s.
* The [longest interruption](metrics/release_gaps_811.csv) occurred during the DA62 landing. With guarded, 4.20 s elapsed between correct labels. All 125 intervening observations were detections on one track. The type was withheld throughout. DA62 led the scores 111 times and DA42 led 14 times. Rank took 3.67 s to recover, with DA62 leading all 109 intervening observations. Publishing the leading score unconditionally would introduce wrong labels in the guarded replay.
* Five of eight secondary episodes received no correct type from either setting. The guarded setting reached five consecutive correct answers in three episodes, compared with two for rank. The increase in secondary frame counts mainly reflects longer coverage of a few aircraft. Full geometric projection alone does not establish that the aircraft was unobstructed.

### Why secondary traffic went unidentified

Run `python -m airwatch.secondary_optics ReleasePair811 SecondaryMargin811`. The [eight secondary episodes](metrics/secondary_optics_episodes_811.csv) show two distinct limitations. During departure passes the distant DA62 and C172P had median projected widths of 18.4 and 16.1 pixels at ranges of 4.65 and 3.90 km. Guarded missed all 245 exposures. The three unanswered landing episodes were much larger but near the image boundary. In the A320neo episode the reference outline never had a tenth of a box width or height to spare on every side. All 44 associated detections appeared to pass that margin test. Their estimated widths were only 68% of the reference width at the median, and all 44 detections carried the limited-outline flag.

The [geometry comparison](metrics/secondary_optics_grid_811.csv) varies the original horizontal angle for each pass while keeping aim, position and aspect ratio fixed. Counts below require at least 120 projected pixels of width plus a quarter of the box width or height to spare on each side. This width is a diagnostic reference. Only the 5,347 primary and 2,216 secondary exposures already fully in view are included.

| Output size | Original angle, primary | Original angle, secondary | 10% wider, primary | 10% wider, secondary |
|---|---:|---:|---:|---:|
| 1280 × 720 | 3,797 | 1,293 | 3,055 | 838 |
| 1920 × 1080 | 5,344 | 1,664 | 5,160 | 1,971 |
| 3840 × 2160 | 5,347 | 1,664 | 5,347 | 1,971 |

For the next native capture, test a 10% wider horizontal field at Full HD. It adds 307 secondary opportunities under this criterion at a cost of 184 primary opportunities relative to the original Full HD field. At 720p the smaller aircraft images outweigh the improvement in border clearance. These projections do not measure recognition gains, occlusion or runtime. A physical phone mount still needs a fixed field of view and measured calibration.

## Sealed weather comparison

The [frozen protocol](metrics/reserve_protocol_811.json) records the selection at 23:27:01 UTC on 22 December 2026, before the first evaluation file was inventoried. Its SHA-256 identifier is `52a6118ff2925f8ff8451114a7781e1ff507d6f3d5836bb76e2f21178932d484`. It fixes the two inference configurations, their shared network weights, runtime, camera, source dependencies and scoring endpoints. The two weather conditions are held out. The location, aircraft and flight paths remain part of the same simulator. This comparison measures transfer to different weather on familiar passes.

`python -m airwatch.reserve_protocol preview guarded` checks the detector, masks, outline heads, runtime versions, inference code and reference geometry without listing or opening reserve recordings. A preview is not a selection. The proposed comparison pairs the guarded on-demand candidate with a rank baseline using the same weights, release filters, camera and scene clock. Both reset the tracker for every clip. Neither receives aircraft reports or an assumed runway.

After selection, `python -m airwatch.reserve_protocol freeze guarded` creates a single local receipt in `Results/Recognition/WeatherReserve`. Preserve its printed fingerprint with the experiment record. Supply the fingerprint to `python -m airwatch.reserve_run` only when ready for the final evaluation. The runner verifies the receipt, binds the input files by hash and alternates which policy runs first between clips. It records visual observations without calculating scores. A restart with the same fingerprint reuses only complete verified records. Changes to the selected pipeline, runtime, models or recordings stop the comparison. Completed runs cannot be overwritten through this command.

Once `complete.json` exists, run `python -m airwatch.reserve_audit <fingerprint>` with the original fingerprint. The audit checks every observation file against the completion receipt before scoring any clip. It writes a single set of CSVs and their checksums under `Results/Recognition/WeatherReserve/audit/`. Compare the primary and secondary aircraft separately. The paired angular percentiles use only the exposures localized by both policies. The other angular percentiles use all matches for each policy. Check the counts of missed and withheld calls alongside both.

The transition table shows what each policy did on the same exposure. The confusion table includes assigned type calls only. If there are incorrect or unmatched type calls, the error ledger records their clip, frame and track. Timings measure CPU analysis including the camera crop and exclude video decoding and rendering. The archived `SustainWeather811` development run predates the common release filters. The paired comparison reruns rank with those filters enabled.

Run `python -m airwatch.paired_report --token <fingerprint>` after the audit to verify the saved observations and reconcile the tables. The same check on the development rehearsal uses `python -m airwatch.paired_report --development ReleasePair811`. It checks matched projection counts, totals by film and aircraft, type transitions, confusion counts, unmatched calls, error records and timing totals. Gains count exposures with a correct answer from the candidate only. Losses count correct answers from the baseline only.

## What changes

* The default `basic` sweep uses two motion residuals. `persistent` looks for support near the previous exposure. `timed` looks about 100 ms back to reduce frame-rate sensitivity. `sensitive` removes a local noise floor when ranking motion.
* The candidate detector predicts foreground, center, size and pose. All foreground type logits are identical by design. Use it with `--method silhouette`. A separate foreground network estimates a mask. Only filled binary outlines, centered and reduced to 48 by 28, enter the type network. The decision may still depend indirectly on paint through missed detections, crop alignment and segmentation.
* `--crop-mode cycle` rotates through 90%, 100% and 110% crop widths across exposures. `triple` averages all three on each exposure. The default is `native`. `--history` sets the causal score history in seconds.
* In the training experiment, masked tail brightness, body paint, stripes, sensor blur and contrast vary independently of the label. The outline loss can penalize disagreement across transformed views of a single exposure and upweight the DA42 and DA62. Baselines vary augmentation, consistency, class weights and network width. Some comparisons change several factors together. Check the job arguments before attributing an improvement to one factor.

## Splits and controls

Each condition contains one departure and one landing for each of the same five simulated meshes. All WX captures use local scenery and identical camera settings. `WX_Dry` and `WX_Rain` share storm lighting and wet pavement. Only the rain control changes. Other conditions also change fog, wind or daylight. Each flight is 18 seconds. See [capture settings](../airwatch/weather_trials.py).

| Role | Runs | Use |
| --- | --- | --- |
| Training | LocalTrain, LocalSurface, WX_Dry, WX_Rain, WX_Showers | Train models, build foreground patches |
| Development | WX_Heavy | Compare methods and tune operating point |
| Transfer check | M4, M6 | Inspect performance on existing hybrid captures |
| Sealed evaluation | WX_ReserveLight, WX_ReserveSquall | Score the frozen choice and baseline once after selection |

The reserve evaluates weather transfer on known geometry. It cannot establish generalization to other airports, meshes, viewpoints or real aircraft. Training patches and synthetic paint masks use projected geometry offline. Runtime input is image, calibration and time. An optional runway constraint can veto a type decision based on estimated dimensions. Report the visual decision separately. Never use the aircraft report to select a type.

## Reproduce locally

Run from the repository root using the [recognition environment](RECOGNITION.md) with training dependencies. New captures require the configured Windows render workstation and existing local assets. Omit `--capture` to list trials. The worker accepts a timezone-aware deadline up to 24 hours ahead, finishes its active step and resumes completed jobs by name and arguments. Use a fresh results directory for changes to code or training data. Keep at least 12 GiB free before capture.

```powershell
python -m unittest airwatch.test_airwatch airwatch.test_weather check_stream
python -m airwatch.weather_trials --capture
$until = (Get-Date).ToUniversalTime().AddHours(12).ToString('yyyy-MM-ddTHH:mm:ss+00:00')
python -m airwatch.weather_campaign --until $until --seeds 811 812 813
python -m airwatch.weather_report
```

Outputs are local under `Results/Recognition/weather`. Inspect `jobs/status.json`, the named job log, `REPORT.md`, `per_run.csv` and `paint_summary.csv`. Job completion records include the arguments for reproducing each score. The worker never replaces bundled models. Here is a full-rate candidate replay after seed 811 has produced the required files.

```powershell
$root = 'Results/Recognition/weather'
$models = @('--weights', "$root/Robust811/detail.onnx", '--segment', "$root/Edge811/mask.onnx", '--outline', "$root/Twin811/outline.onnx")
python -m airwatch.score @models --groups WX_Heavy --stride 1 --centerline --sweep timed --name weather/Timed811 --save
python -m airwatch.track_audit --name weather/Timed811
python -m airwatch.paint_replay @models --groups WX_Heavy --sweep timed --stride 1 --name Repaint811
```

## Continuous evaluation

While the training campaign runs, an optional second process evaluates newly exported models. Start it from a separate terminal in the same environment, using the same deadline. The example follows a campaign ending at 00:30 UTC on December 23, 2026. Use a future time within 24 hours.

```powershell
python -m airwatch.weather_follow --until 2026-12-23T00:30:00Z
```

The evaluator checks completion records every five seconds when idle. Its separate lock prevents a second evaluator from joining. It takes one job at a time, runs below normal priority on Windows and finishes the active job at the deadline. Each detector gets a run with the bundled silhouette classifier, then matched mask and outline exports get their own runs. The timed motion filter is fixed across these comparisons. Each run includes full-rate heavy-rain replay and a stride-3 Diamond paint test. Training never waits for this queue. Concurrent latency numbers are screening measurements.

Open `Results/Recognition/weather/ACTIVITY.md` to see the current model, log freshness and completed replay results. Reload the file to see the latest snapshot. A 180-second log silence calls for inspection. It does not prove a hang. A failed replay leaves a marker in `follow/*.error` and the next experiment proceeds. Review the matching log and archive the error marker after correcting the cause to requeue that job. Preserve job names and weights during the campaign.

## Read the results

The first Windows replay is archived in [scores](metrics/weather_initial.csv), [frame outcomes by flight](metrics/weather_initial_confusion.csv) and [paint tests](metrics/weather_initial_paint.csv). BasicFull used the bundled networks and the basic sweep. TimedCorrected paired FourWeather (seed 809 trained on the first four training sets) with the timed sweep and bundled outline networks. Both processed every frame of WX_Heavy on CPU with other jobs running. Across visible frames the correct type rate went from 31.1% to 74.7% and the wrong type rate from 1.7% to 3.8%. The detector and motion filter changed together. These are development results before the runway veto.

1. Count correct decisions, incorrect decisions and abstentions against **all visible exposures**. Report DA42 and DA62 separately, for both maneuvers. Inspect the confusion counts in `stress.csv` in order of abstention, C172P, DA42, DA62, A320neo, B739. A low switch count alone can hide a constant prediction or mass abstention.
2. Fixed-crop stress isolates segmentation and classification. Full replay changes the sensor image before motion detection and regenerates the history for each treatment. Both approximate paint at the image level. Neither fully renders a different material. Track changes in acquisition, accepted decisions, and label switches among paired decisions. Compare with true material swaps when available.
3. The association audit projects every simulated aircraft and uses one-to-one matching. Secondary traffic can explain extra tracks. Occlusion and incomplete projections limit the interpretation of unmatched tracks. The motion gate is a diagnostic because slow taxi traffic can resemble stationary clutter.
4. Use stride 3 for screening only. Validate at stride 1 on identical inputs, record p50 and p95, and aim for p95 below 33.3 ms at 30 Hz. The timer covers the visual pipeline and excludes video decoding, rendering, networking and scoring. Confirm separately with the live stream. Load from parallel jobs affects these numbers. Apple Silicon needs its own test.
5. Aggregate per flight and seed. Frame counts describe repeated exposures of the same aircraft. Resampling whole clips gives a descriptive spread on this synthetic design. It cannot supply independent real-world uncertainty.

### Full-pipeline paint control

The [first paired replay](metrics/weather_diamond_paint.csv) ran six independent tracking histories per flight. Across 724 sampled heavy rain exposures of the two Diamonds, the unmodified run identified 474 correctly. A bright tail reduced that count to 353. Of the 422 cases where both gave a type, 75 switched labels. In 203 other cases only one gave a type. No inference input includes the mask used to edit sensor luminance. This is an image perturbation test at stride 3. Repeat at full rate for model selection.

```sh
python -m airwatch.paint_replay --name TimedPaint --groups WX_Heavy --models DA42 DA62 --weights Results/Recognition/weather/FourWeather/detail.onnx --sweep timed --stride 3
```

### Where to filter the rain

The training set stores the raw motion residual. The timed sweep attenuates brief changes to suppress streaks. To isolate where filtering helps, `--sweep split` restores the original residual before segmentation. `--sweep rank` uses the filtered residual to locate motion peaks and the original residual in both neural networks. All three modes search exactly the same peaks.

With Robust811, Edge811 and Twin811 on all 5,347 visible WX_Heavy frames, the [residual comparison](metrics/weather_residual_811.csv) found the following visual decisions before any runway constraint.

| Mode | Correct | Wrong | No decision | DA62 correct / visible |
| --- | ---: | ---: | ---: | ---: |
| timed | 4,560 | 109 | 678 | 547 / 1,066 |
| split | 4,571 | 83 | 693 | 558 / 1,066 |
| rank | 4,547 | 52 | 748 | 555 / 1,066 |

The rank variant cut wrong decisions, at a cost of more abstentions. The split timing overlaps an Unreal build, so retest latency under controlled load. This comparison used one seed and the same synthetic trajectories. It has no bearing on the sealed evaluation.

Run `python -m airwatch.size_audit LiveRateTwin811` after scoring to group Diamond outcomes by projected width. This uses geometry solely in retrospective analysis. In the [first size audit](metrics/weather_sizes_811.csv), all 109 wrong type calls were DA62 mistaken for DA42 at widths of 100–139 pixels. On landing, the model correctly identified all 172 DA62 exposures at 140 pixels or wider. Size changes with aspect, time and background in these clips. Do not use the observed boundary as a type rule.

### Rendered body material test

Rebuild the project before first use. The offscreen-only `-OpticsDiamondPaint` option replaces one textured body material slot on each moving Diamond. Both aircraft receive the same finish. The existing white, blue or red Unreal material changes lighting response as well as color and removes detail in that slot. It leaves the mesh, separate glass and propeller materials, and parked aircraft untouched. The renderer reports the active treatment only after checking both overrides. The capture code verifies the treatment, and the recognition pipeline never receives it.

The following example records five separate local DA62 landings and scores them at full rate. Run from the repository root after defining `$models` above. Stock and repeat are independent captures with the original materials. The additional three captures use the same flight and weather settings. Omit the actor and phase options to render both aircraft in both maneuvers.

```powershell
python -m airwatch.material_trials --actors DA62 --phases landing --capture
python -m airwatch.score @models --groups Coat_DA62_landing_ --stride 1 --sweep timed --backend cpu --name weather/Mat811Landing
python -m airwatch.material_eval Mat811Landing
```

Compare `materials.csv` against the repeat control. Separate captures can differ in timing, precipitation and sensor noise. The evaluator aligns mutually nearest visible scene timestamps within 16.67 ms and counts each exposure at most once. It reports coverage, correct answers, label switches among paired decisions and changes in detection or acceptance. These are development data. No Coat run enters the training loader.

The [DA62 landing pilot](metrics/material_landing_811.csv) shows why timing controls matter. With the timed filter and Twin811, the white body had 66 correct calls against 103 on stock across 156 matched exposures. The stock repeat changed acceptance in 49 of 223 matched exposures. Capture delivery varied from 19.6 to 40 Hz under load. Treat this as a diagnostic. Match the sampling cadence and repeat trials before attributing the difference to the paint.

### Matched camera timing

`material_cadence` chooses a shared sequence of exposures before running the detector. For each grid tick it picks the narrowest time span containing a real frame from every finish, within the skew bound. It never interpolates or reuses a frame. The default clock uses nominal ticks, while `--clock measured` keeps each selected exposure's timestamp. Both score the original aircraft pose at actual exposure time. Timing checks reject less than 16 seconds of overlap, less than 80% tick coverage or gaps of 350 ms or more, which would retire live tracks.

```powershell
python -m airwatch.material_cadence --check
python -m airwatch.material_cadence GridTest @models --actors DA62 --phases departure --crop-mode polarity
```

For a controlled recapture use `python -m airwatch.material_trials --stepped --actors DA62 --phases landing --capture`. This advances the simulator by 1/30 s per rendered sample, seeds sensor noise from simulation time and encodes against that clock. Check it with `python -m airwatch.material_cadence --check --stepped --actors DA62 --phases landing --hz 30 --skew-ms 2`. Repeat these flags in the scoring command. Use `--take 2` to preserve an earlier attempt. Keep separate records of wall-clock rendering speed and replay inference latency. Stepping is for timing controls only.

The [DA62 departure pilot](metrics/diamond_departure_grid.csv) retained 157 of 179 ticks at 10 Hz. The timed baseline identified the DA62 correctly on both stock controls at 31 ticks and on **all five** captures at only two. The polarity option pools foreground predictions from opposite contrast signs with the same motion image. It achieved 45 and 19 respectively. This reduces sensitivity to reversing contrast on a fixed crop. It cannot guarantee paint independence through detection and tracking. All five captures must be correct at the same tick for the strict score. Misses and abstentions count against it. Flight-level counts repeat on each material row. The first landing set lost 2.3 seconds between shared observations and failed the timing screen.

### Screening more than one classifier

Use the stepped recordings to evaluate several type networks on the same tracks. The first pass caches every candidate crop, including clutter. Subsequent passes reuse the same detector outputs. The cache key includes file hashes, the selected frame indices and times, detector weights, sweep mode and relevant source versions. Stored track crops are local evaluation data. Never train on them.

```powershell
python -m airwatch.material_matrix Stage811Timed --detector Robust811 --heads Twin811 Balanced811 Standard811 Unpaired811 --actors DA62 --phases landing
python -m airwatch.material_cadence Direct811Timed @models --stepped --actors DA62 --phases landing --hz 30 --skew-ms 2
python -m airwatch.material_parity Stage811Timed Direct811Timed Twin811
```

Each network sees the same image patches and maintains independent track history. Only the evaluator uses simulated poses to match predictions. `conditions.csv` separates visibility, acquisition, answers and paint switches. `ticks.csv` contains every visual decision, with an empty cell for a miss or abstention. `stability.csv` counts ticks where all finishes were answered, all were correct, all agreed on the same wrong type, or accepted labels differed. Two additional columns separate wrong variant calls from missing answers when both stock controls were correct. Compare cached results to a direct replay before using them. Always time the uncached pipeline.

The first stepped DA62 landing produced exactly 540 frames per finish with zero measured time skew. Delivery ran at 16.1–20.2 fps on this workstation under load. All 2,700 decisions, including abstentions, agreed between the cached and direct Twin811 timed runs. The direct replay's slowest clip p95 was 27.2 ms of recognition compute. A single trajectory provides a controlled comparison and cannot establish performance on new aircraft.

The [24 candidate comparisons](metrics/stepped_landing_811.csv) use the same five renderings and detector. Repeat the matrix command with `--sweep split` and `--sweep rank` under new output names to reproduce the other sweeps. Among these configurations the highest total correct count came from Balanced811 with rank filtering and polarity pooling. Standard811 led on the stricter simultaneous score but made more wrong calls overall. In particular, it agreed on the wrong label for 21 ticks across *every* finish. Agreement alone is insufficient.

| Classifier and settings | Correct / 2,700 | Wrong | Missed or abstained | All finishes correct / 540 |
| --- | ---: | ---: | ---: | ---: |
| Twin811 timed, native | 1,575 | 288 | 837 | 215 |
| Balanced811 split, polarity | 2,082 | 74 | 544 | 295 |
| Balanced811 rank, polarity | 2,128 | 87 | 485 | 305 |
| Standard811 rank, polarity | 2,096 | 237 | 367 | 342 |

For Balanced811 with rank and polarity the white body still had just 333 correct decisions, compared with 456 on stock and 468 on the stock repeat. This gap warrants investigation on the other three passes. All rows describe one DA62 landing. DA42 and other aircraft remain essential before selecting an operating point.

### Training on the hardest views

The optional hard-view loss retains the same input, architecture and inference cost. For each exposure, it averages the two largest valid per-view classification losses, or the only valid one if just one mask survived. An exposure with no masks contributes nothing. `--hard-fraction .5` mixes this term equally with the original classification objective. The consistency term stays unchanged. Compare against Balanced811 using the same training crops and seed.

```powershell
python -m airwatch.weather_head Hard811 Edge811 --seed 811 --twin-weight 1 --consistency 1.5 --hard-fraction .5
python -m airwatch.material_matrix Hard811Screen --detector Robust811 --heads Hard811 --actors DA62 --phases landing
```

In the [first hard-view run](metrics/hard_view_811.csv), native all-finish successes dropped from 249 to 184 of 540 compared with Balanced811 on the timed filter. Polarity pooling narrowed the gap to 262 versus 278, with fewer total answers. This run offers no reason to replace the balanced loss.

### Both Diamonds in heavy rain

All 20 stepped recordings passed the timing check. Four maneuvers × 540 common scene ticks × five finishes produced 10,800 exposures. These are correlated synthetic samples of two meshes. The development experiment can expose paint sensitivity but cannot establish accuracy on real traffic. A second stock pass measures ordinary render variability.

We compared [12 individual configurations](metrics/stepped_rank_811.csv) and [15 combinations of model weights and track memory](metrics/stepped_pool_811.csv). The detector and track crops stay fixed. The two classifiers see independently estimated binary outlines. We average probabilities once per track per frame, using one estimate if only one mask survives. No valid mask means no decision for that exposure. Equal weighting is available in live detail mode via `--pair MASK HEAD`. The second model uses the native crop. The defaults are unchanged.

| Rank detector setup | Correct | Wrong | Located but undecided | Missed | Ticks correct on all five finishes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Balanced811 polarity, 1.2 s | 7,284 | 274 | 1,733 | 1,509 | 644 / 2,160 |
| Standard811 native, 1.2 s | 7,218 | 282 | 1,791 | 1,509 | 766 / 2,160 |
| Equal pair, 1.2 s | 7,389 | 150 | 1,752 | 1,509 | 801 / 2,160 |
| Equal pair, 2.4 s | 7,293 | 91 | 1,907 | 1,509 | 772 / 2,160 |

With the 1.2 s pair, only 2 of 3,706 stock-to-variant comparisons with two accepted labels switched type. Decision availability still changed on 1,987 of 6,480 comparisons, versus 253 of 2,160 for repeat stock. Of the 150 incorrect calls, 149 were on the DA62. On DA42 departure, blue yielded 180 correct decisions versus 479 for stock, partly from lost detections (304 found versus 483). This is substantial residual paint dependence.

The separate five-type WX_Heavy development replay at stride one gave the pair 4,746 correct, 63 incorrect, 255 localized abstentions and 283 misses in 5,347 exposures. Balanced811 polarity alone had 4,718 correct and 42 incorrect. The extra coverage cost errors on this replay. Worst clip p95 for the pair was 18.43 ms on the Windows CPU during training. This times visual processing on a single detail lens, excluding video decode and rendering. Hardware load differed across trials. There is no Apple timing here.

The [uncached 20-clip replay](metrics/stepped_direct_pair_811.csv) agreed with the equal pair on all 10,800 labels or abstentions. The slowest clip p95 was 18.06 ms. The [gap audit](metrics/stepped_gaps_811.csv) found 224 initial misses and 1,285 missed detections between hits. Of those, 1,255 exposures lay within gaps shorter than the tracker expiry of 350 ms. The audit measures possible opportunities to search again using visual track history. It does not establish that a track ID survived or that any of those misses are recoverable. No predictions are interpolated.

Reproduce from the training outputs and stepped renders. Each screen needs a new local output name. The report accepts either a complete screen or separate runs for the four maneuvers with identical weights. The pool checks both individual endpoints against their recorded predictions. Compare cached decisions against uncached inference before using any timing.

```powershell
python -m airwatch.material_cadence --check --stepped --hz 30 --skew-ms 2
python -m airwatch.material_matrix AllRank --detector Robust811 --heads Twin811 Balanced811 Standard811 Unpaired811 Wide811 Hard811 --sweep rank
python -m airwatch.material_report AllSummary AllRank
python -m airwatch.material_pool AllPool AllRank --first Balanced811 polarity --second Standard811 native
$b = 'Results/Recognition/weather'
$models = @('--weights',"$b/Robust811/detail.onnx",'--segment',"$b/Edge811/mask.onnx",'--outline',"$b/Balanced811/outline.onnx",'--pair',"$b/Standard811/mask.onnx","$b/Standard811/outline.onnx",'--crop-mode','polarity','--sweep','rank','--backend','cpu')
python -m airwatch.material_cadence AllDirect @models --stepped --hz 30 --skew-ms 2
python -m airwatch.material_parity AllPool AllDirect Balanced811
python -m airwatch.material_gaps AllDirect
python -m airwatch.score @models --groups WX_Heavy --stride 1 --name weather/PairHeavy
```

### Rechecking short detection gaps

The optional `--recheck` search runs after ordinary tracking. It places four crop widths near each of at most two unmatched detail tracks, using one extra batch at most. Only current image evidence can supply a measurement. Two agreeing proposals, a confidence gate, a motion gate and a check for competing tracks are required. A local recovery cannot create a new track or extend the 350 ms limit since the last ordinary detection.

`--confirmations 10` withholds accepted type, pose and inferred distance until ten independent full-frame detections have been reported on that track. Local recoveries do not increment the count. Bearing and unconfirmed classifier scores remain available. This parameter counts observations, so its time cost depends on actual camera cadence. Both switches default off.

| Full-rate WX_Heavy, 1.2 s history | Correct | Wrong | Located but undecided | Missed | Calls on unexplained observations | Worst clip p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Equal pair | 4,746 | 63 | 255 | 283 | 12 | 18.43 ms |
| Add recheck | 4,921 | 63 | 272 | 91 | 20 | 23.18 ms |
| Also require ten hits | 4,856 | 55 | 345 | 91 | 1 | 18.16 ms |

On the [matched development exposures](metrics/recheck_heavy_811.csv), the ten-hit trial recovered 155 previously missed frames as correct and lost 54 correct decisions to abstention. DA42 had 1,007 correct of 1,067. DA62 had 737 correct of 1,066 and all 55 errors. Track auditing uses the rendered fleet after prediction. An unexplained observation has no projected match and may reflect a localization error, occlusion or clutter. The [confirmation sweep](metrics/recheck_support_811.csv) shows a cost of up to 700 ms to the first correct type at ten hits relative to recheck alone. Live inference matched the saved-observation gate. Timings are separate runs under varying CPU load.

The [stepped paint comparison](metrics/recheck_paint_811.csv) exposes the tradeoff. Recheck reduced stock-to-repaint detection changes from 1,113 to 97 of 6,480 matched pairs. Correct decisions rose from 7,389 to 8,170 across 10,800 exposures, while errors rose from 150 to 209. Combining recheck with a 2.4 s history and ten confirmations gave 7,975 correct and 116 wrong. It still switched labels in 15 of 4,142 paired decisions and changed answer availability 1,715 times. Detection consistency alone does not solve livery dependence.

The [older hybrid recordings](metrics/recheck_hybrid_811.csv) favor keeping recovery optional. With the 1.2 s pair, rechecking and requiring ten hits gained no additional target detections in M4 or M6. It dropped 30 correct decisions on M4 and 25 on M6. M6 unexplained type calls rose from 13 to 24 despite zero target classification mistakes. M4 and M6 have different views and conditions and are reported separately. All trials here use development data.

To reproduce, use the model arguments above, a fresh output name for each trial and `--save` to retain observations for auditing.

```powershell
python -m airwatch.score @models --groups WX_Heavy --stride 1 --save --name weather/Reference
python -m airwatch.score @models --groups WX_Heavy --stride 1 --save --name weather/Recover --recheck
python -m airwatch.score @models --groups WX_Heavy --stride 1 --save --name weather/Confirmed --recheck --confirmations 10
foreach ($run in 'Reference','Recover','Confirmed') { python -m airwatch.track_audit --name "weather/$run" }
python -m airwatch.replay_delta PairedResults Reference Recover Confirmed
python -m airwatch.confirmation_sweep Evidence Recover --verify-ten Confirmed
python -m airwatch.material_cadence Recovered @models --stepped --hz 30 --skew-ms 2 --recheck
python -m airwatch.material_cadence Longer @models --stepped --hz 30 --skew-ms 2 --recheck --history 2.4 --confirmations 10
python -m airwatch.material_report PairedFinishes AllDirect Recovered Longer --direct
```

For the hybrid comparison, repeat the scoring and track audit with fresh names and `--groups M4 M6`. Compare the reference, a reference with `--history 2.4` and the ten-hit trial via `airwatch.replay_delta` with the same group option.

### Longer histories and ambiguous scene motion

The 6 s candidate uses the same equal pair with `--history 6 --recheck`. The history is a rolling average on a single tracker ID. It can start reporting as soon as the standard confidence, mask and track gates pass. The 12 s upper bound permits further trials. Longer memory can preserve a wrong identity after a track swap.

The optional `--clutter-check` withholds type, range and pose when a smaller observation overlaps a much larger silhouette, has fewer than six independent recent hits or lacks coherent displacement or expansion. It retains the bearing and marks the reason. Local recoveries never count as independent hits. The motion fit spans up to 1.5 s. The overlap condition persists for 150 ms following a match. This is intended for a stationary detail camera. It may withhold legitimate stationary, distant, head-on or closely crossing aircraft.

Inspection of M6 crops showed a windsock oscillating at the same location and a separate detection on part of a larger aircraft wing. The check uses relative motion and overlap without memorizing scene coordinates. The [matched replays](metrics/motion_811.csv) show the effect of the longer window separately from the motion check. The [replay audit](metrics/motion_reasons_811.csv) reproduced all 12,892 observations, including bearings and withheld decisions, from saved six-second outputs.

| WX_Heavy setting | Primary correct | Primary wrong | Misses | Localized abstentions | Wrong secondary calls | Unexplained calls |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2.4 s | 4,897 | 60 | 91 | 299 | 57 | 20 |
| 6 s | 4,922 | 8 | 91 | 326 | 57 | 20 |
| 6 s plus clutter check | 4,897 | 2 | 91 | 357 | 56 | 0 |

**Primary-only accuracy misses a significant failure.** Under the motion check only 50 of 106 accepted secondary type calls on WX_Heavy were correct. The DA62 in the C172P departure recording was frequently called DA42. On M6 the check reduced unexplained type calls from 31 to 3 but lost 15 correct secondary calls and 9 correct primary calls. M4 lost 19 correct secondary calls and 10 correct primary calls. Unexplained observations and secondary calls are distinct from the primary error count.

The [20 stepped renders](metrics/motion_paint_811.csv) yielded 8,399 correct, 50 wrong, 279 missed and 2,072 localized abstentions with the motion check. A total of 1,002 of 2,160 ticks were correct under every finish. All 15 stock-to-variant label disagreements among 4,330 paired decisions came from the white DA62 departure. The blue DA42 departure still had only 148 correct of 540. These results preclude claiming livery independence. Timings under simultaneous training and multiple full-rate replays reached 58.98 ms p95 on the slowest M6 clip, exceeding a 30 Hz budget.

Run the following after creating the local models. Each output name must be fresh. The training-only coverage survey counts projected secondary airframes at least 60 pixels wide with no projected overlap with other airframes. Buildings and terrain can still occlude these candidates. It neither trains a model nor uses the reserve recordings.

```powershell
python -m airwatch.score @models --groups WX_Heavy M4 M6 --stride 1 --save --name weather/Six --history 6 --recheck
python -m airwatch.score @models --groups WX_Heavy M4 M6 --stride 1 --save --name weather/MovingSix --history 6 --recheck --clutter-check
foreach ($run in 'Six','MovingSix') { python -m airwatch.track_audit --name "weather/$run" }
python -m airwatch.replay_delta MotionStudy Six MovingSix --groups WX_Heavy M4 M6
python -m airwatch.clutter_audit MotionReasons Six --verify MovingSix --groups WX_Heavy M4 M6
python -m airwatch.material_cadence SteppedMotion @models --stepped --hz 30 --skew-ms 2 --recheck --history 6 --clutter-check
python -m airwatch.traffic_views TrainCoverage
```

### Secondary-view training comparison

`airwatch.traffic_campaign` runs one ordered comparison under a single-process lock. Each stage begins when its predecessor finishes. The queue stops starting new stages at the explicit UTC deadline. It checks for at least 10 GiB of free disk space before each stage. The independently running main training queue can continue with its own seeds.

The first trial uses the existing MovingSix811 baseline, Balanced811 training features and Edge811 foreground network. It replaces 25% of the training exposures for each of C172P, DA42 and DA62 with same-class secondary views. The full number and order of class labels, the eight transformations per exposure, seed and number of optimization steps remain fixed. Secondary training crops come only from the five training groups. The second classifier, detector and inference settings stay unchanged. This is a test of viewpoint coverage on repeated synthetic trajectories. It does not measure generalization to new meshes or real rooftop cameras.

```powershell
$deadline = [DateTimeOffset]::UtcNow.AddHours(3).ToString('o')
python -m airwatch.traffic_campaign Mix811 --seed 811 --fraction .25 --until $deadline
```

Inspect `Results/Recognition/weather/TrafficMix811/traffic.json` for every replacement, `TrafficReplayMix811/tracks.csv` for the multi-aircraft audit, and `TrafficDeltaMix811/delta.csv` for paired errors and abstentions. Use a new tag for different settings. Completed crop files are checked against their source recordings and projection metadata on resume. Geometry-based selection cannot exclude building occlusions.

The first training manifest records 723 unique secondary exposures replacing the same number of primary exposures out of 4,860. The replacements include 244 C172P, 245 DA42 and 234 DA62 exposures. All five training groups are represented.

To isolate secondary traffic, run `python -m airwatch.secondary_delta SecondaryMix811 MovingSix811 TrafficReplayMix811` after both track audits finish. Each row compares the same clip, exposure and projected secondary aircraft, even when track IDs differ. The output includes a file by group and another by clip and secondary type. Its denominator is the union of secondary aircraft observations localized in at least one replay. It cannot estimate the number missed by both. As a cross-check, the [motion filter comparison](metrics/secondary_motion_811.csv) preserves the same 479 secondary localizations in heavy rain while withholding 21 previously correct and one previously incorrect call.

The [timing repeat](metrics/motion_retime_811.csv) reproduced all 12,892 observations, but the slowest M6 clip still reached 47.78 ms p95. New replay summaries report `timed_frames`, `over_30hz_budget`, p99 and OpenCV thread count. Use the timed frame count as the latency denominator. Accuracy uses only frames with a visible reference target. `airwatch.score --opencv-threads 1` enables a single-thread OpenCV comparison with ONNX Runtime settings unchanged.

### Matched OpenCV timing

Use `airwatch.paired_timing` to compare one and two OpenCV threads within a single replay. Each configuration has separate detector, tracker and classifier state. Both receive the same decoded frames in chronological order. The first configuration alternates every eight frames. Timings include the crop and analysis, excluding decoding, thread changes, serialization and verification. The first 30 samples of each clip count toward exact output comparison but are excluded from steady-state latency. The script exits with an error after saving the measurements if any observation differs.

```powershell
python -m airwatch.paired_timing @models --groups WX_Heavy --name TimingSmoke --max-clips 1 --limit 90 --warmup 30 --block 8 --history 6 --recheck --clutter-check
```

The [Windows smoke test](metrics/thread_smoke_811.csv) compared 90 frames of the first B739 departure clip, with 82 observations and no mismatches. Of the 60 timed frames, five exceeded 33.33 ms with one thread and none with two. Training was active during this short check. For a full comparison, omit the clip and frame limits, use a new output name and repeat under a recorded load. The mismatch count appears on both rows of each clip. Count it once.

The monocular estimate now reuses the robust range fit and skips projecting historical rays unless a runway constraint needs them. Runway-conditioned speed still uses the ray history. These changes preserve the original decision and range formulas.

### Detector input preparation

Search, refinement and recovery now fill the same eight-window detector buffer. Training and callable detector adapters keep the original extraction interface. Verification compared 570 synthetic windows against the previous implementation. A separate check against saved outputs from the rain DA62 departure, rain DA42 landing and M6 DA62 departure matched all fields on the first 48 frames of each clip. Together they contained 206 observations, including 38 recovered observations.

Run `python -m airwatch.benchmark --patches --iterations 40` for the [synthetic input timing comparison](metrics/patches_811.csv). It alternates implementations on the same input, checks every float32 batch and excludes network inference. For 30 windows the median dropped from 4.61 to 3.36 ms on this Windows run. The four-window p95 rose from 0.56 to 0.69 ms. Whole-pipeline timing still needs measurement under comparable load.

### Secondary traffic and paint sensitivity

The [secondary comparisons](metrics/secondary_mix_811.csv) match detections by clip, frame and reference aircraft. Replacing 723 training examples with other aircraft of the same type in the scene reduced wrong secondary calls in heavy rain from 56 to 4. All 52 changes were abstentions. Correct calls rose from 50 to 52 among 479 localized secondary exposures. Primary correct counts changed from 4897 to 4934 in heavy rain, 2616 to 2613 in M4 and 2632 to 2589 in M6. Under concurrent Windows load, 953 of 5347 heavy-rain frames exceeded 33.33 ms for visual processing. M4 and M6 had 436 of 2683 and 986 of 2705 over budget respectively. These figures exclude decoding and rendering.

In the [stepped comparison](metrics/paint_mix_811.csv), wrong calls fell from 50 to 5 in 10,800 exposures. Correct calls also fell by 48. Consistently correct decisions across all five finishes fell from 1002 to 934 of 2160 aligned ticks. Blue DA42 departure regressed from 148 to 129 correct out of 540. White DA62 departure improved from 230 to 317 correct, with 42 and 5 wrong calls respectively. These are correlated exposures from synthetic development flights. The same-paint repeat also varies.

The [decision timeline](metrics/paint_onset_811.csv) measures scene time from first shared visibility to the fifth consecutive correct call. A gap longer than 100 ms or an omitted exposure breaks the streak. A blank means the criterion was never met. This diagnostic includes waiting for the track to confirm. It does not measure inference latency.

```powershell
python -m airwatch.secondary_delta SecondaryMix811 MovingSix811 TrafficReplayMix811
python -m airwatch.decision_timeline OnsetCoats811 MovingSixStep811 TrafficStep811 --stepped
python -m airwatch.weather_review KDABCompare811
```

Use fresh output names. The ten-second review shows baseline visual decisions in the first six seconds. The final four compare the baseline and TrafficStep811 on matched DA62 recordings. Titles identify the simulated aircraft. The fixed 4× crops are for inspection only. The evaluation reads the native sensor. Add `--save` to material_cadence to archive all per-frame tracks.

For an offline sensor comparison, use `python -m airwatch.material_trials --stepped --edge 1536 --actors DA62 --phases departure` to preview the run names. Add `--capture` to render. Pass the same edge, actors and phases to material_cadence with `--hz 30 --skew-ms 2 --stepped --check`. Compare native processing with a separate `--normalize` replay. The new recordings use separate names. Keep the same 1024 cube and field of view. At 1536×864 fixed pixel blur has a smaller angular footprint than at 1280×720.

### Native detail sensor tests

The Windows stream supports a single compact offscreen 1920×1080 detail view after rebuilding the Unreal modules. The six-eye limit remains 1536 pixels per cell. The native Full HD film uses the rectangular region of a 1920-square cell. The producer still allocates two 3×2 BGRA arrays, about 169 MiB total at that width. During single-eye stepped recording the reader only converts and queues the active square. It verifies the sequence number after conversion. Setup and array checks still read the complete frame.

Compare sensor modes using the same weights, poses, field of view and full set of paint finishes. Use `--save --stepped --hz 30 --skew-ms 2 --reference-gates` with material_cadence. The last option keeps the minimum motion and classification width thresholds at their original angular sizes for the same lens. Saved coordinates and inferred rays remain in the native calibration. With `--normalize`, detection and outline classification use resampled 1280-wide images. Native processing retains the original detector window sizes in pixels, which changes their angular coverage.

Run `python -m airwatch.sensor_delta DetailNative811 TrafficStep811 DetailStep811` for the [first DA62 departure comparison](metrics/detail_native_811.csv). The first run must use the 1280 baseline. Subsequent runs may include normalized and native processing. Each comparison verifies that all 540 ticks per finish are distinct, fully visible and aligned to the same times. Saved visual decisions must reproduce the scored labels before measuring errors. Paired angle percentiles include only exposures localized in every compared run, including abstentions. Recompute that intersection when adding a run.

At 1536, the median paired angular error fell on all five finishes. Correct calls rose from 1840 to 2064 of 2700, while wrong calls rose from 5 to 75. The white finish alone had 53 wrong calls at 1536. Model selection remains open. Both captures used the same 2048-wide source plates. Separate capture and inference timings reflect different concurrent workloads on the laptop. Use a matched load for throughput comparisons.

### Full HD departures

In the [three native resolutions](metrics/native_departure_811.csv) comparison, 2583 of 2700 DA62 exposures had a measured bearing in every run. The median angular error on this subset was 0.00938° at 720p, 0.00822° at 864p and 0.00743° at 1080p. The lowest 95th percentile was 0.02678° at 864p. The CSV pools raw angular errors across the five recordings before calculating percentiles. It also reports the minimum capture rate and the highest per-clip inference p95 separately.

At Full HD, the model made 1972 correct calls and 47 wrong calls, withheld 630 and missed 51. The [white finish](metrics/native_departure_coats_811.csv) accounted for 37 of the wrong calls. All five recordings reached 29.99 fps or better with the active square copied by the reader. On separate CPU replay, 20 of 2700 exposures exceeded 33.33 ms. This does not establish end-to-end throughput. The earlier captures used a full atlas copy and ran under different loads.

Use the following commands after completing all five captures at each requested size. Pick unused output names. The queue processes one replay at a time and stops on a failed stage. It needs the existing local 811 models, TrafficStep811 baseline and a deadline within 24 hours.

```powershell
python -m airwatch.sensor_delta HDNative811 TrafficStep811 DetailStep811 FullHDStep811
$until = [DateTimeOffset]::UtcNow.AddHours(2).ToString('o')
python -m airwatch.sensor_campaign FullHD --previous DetailStep811 DetailNorm811 --until $until
python -m airwatch.sensor_campaign TwinHD --actor DA42 --until $until
```

Each campaign compares the native detector, a 1280-wide resampled image and the optional `--reference-sweep` mode. The latter ranks peaks on the reduced motion residual, maps their centers back with the pixel-center offset and scales the initial search windows. Both detector passes and the silhouette classifier then sample native-resolution pixels. All modes share the same weights, trajectory and angular decision thresholds. The paired subset may shrink as modes are added.

### Early decisions in heavy rain

The [DA42](metrics/da42_modes_811.csv) and [DA62](metrics/da62_modes_811.csv) departure comparisons use 540 scene ticks per finish. Each table recomputes its paired bearing statistics over the intersection of all its modes. Use only the rows within a table for direct angle comparisons.

* Full HD increased DA42 correct calls from 2107 to 2384 of 2700, with zero wrong calls in both modes. Blue accounted for 289 correct at Full HD versus 129 at 720p. The other 251 blue exposures still lacked a correct identification.
* Full HD native processing produced more correct primary calls on each aircraft than either resizing the entire image or resizing just the motion residual. The residual-only mode reduced wrong DA62 calls from 47 to 37 at the cost of 28 correct calls.
* All 47 native Full HD DA62 errors occurred in frames 14 through 51. The optional `--startup-margin` requires a gap of 0.50 between the strongest two visual scores on first observation. The requirement decreases linearly to the usual 0.18 by 1.5 seconds. A new track starts its own clock. Withheld observations keep the bearing and remove type-dependent pose estimates. A missing decision cannot turn into an identification.

The [startup screen](metrics/startup_screen_811.csv) compares the existing policy, a fixed 1.5-second hold, the declining margin, and a shorter 0.75-second decline. The declining 1.5-second rule withheld all 47 wrong primary calls and 32 correct calls on the ten Full HD departures. The fixed delay lost 206 correct calls. Earlier 720p development clips lost 125 correct calls in exchange for five fewer wrong calls with the declining margin. The rule was selected after examining these errors. Reserve flights and real footage are needed to establish transfer.

```powershell
python -m airwatch.decision_age StartPolicy811 TrafficStep811 FullHDStep811 TwinHDStep811
python -m airwatch.decision_age VerifyStart811 FullHDStep811 TwinHDStep811 --verify StartupHD811
```

For verification, first reproduce the native Full HD departures with both actors in one saved run named StartupHD811, adding `--startup-margin`. The verifier checks every observed track, including secondary aircraft, against the original timestamps, centers, widths, bearing rays and scores. It then checks the accepted labels and withholding behavior. Only the downstream evaluator uses the simulated aircraft positions to select primary tracks.

The [direct Full HD replay](metrics/startup_hd_811.csv) matched the screened decisions on all 6033 track observations across 5400 frames. The primary aircraft received 4324 correct labels, zero wrong labels, 967 abstentions and 109 missed detections. One CPU processing time exceeded 33.33 ms. The largest individual clip p95 was 22.57 ms. Capture, decoding, display and report comparison are excluded. The lower deadline miss count than the baseline cannot be attributed to the rule because concurrent load varied.

### Contrast treatment during training

The replay applies the primary segmenter to the original contrast and its inverse before extracting the silhouette. The baseline training cache used only the original sign. The optional command below regenerates training silhouettes with the replay treatment while holding the seed, class order, replacement list, augmentation sequence and secondary classifier fixed. It schedules native Full HD departures, all 720p paint passes, and the development weather and transfer clips. Use a fresh tag and a deadline within 24 hours.

```powershell
$until = [DateTimeOffset]::UtcNow.AddHours(3).ToString('o')
python -m airwatch.traffic_campaign Pol811 --polarity --until $until
```

Secondary crop caches are versioned by extraction code and library versions. When comparing to a legacy control, the loader checks every regenerated array against the original and recomputes its manifest fingerprint before training. The two model runs must also agree on which secondary aircraft replaced which training rows.

In [matched 1080p departures](metrics/polarity_pairs_hd_811.csv) the contrast-pooled training variant made 4351 correct and 46 wrong calls before applying the early decision rule. The earlier head had 4356 correct and 47 wrong calls. With the startup rule, the variant had 4321 correct and one wrong versus 4324 correct and zero wrong. Agreement across all five finishes fell from 593 to 584 of 1080 ticks. In [720p departures and landings](metrics/polarity_pairs_720_811.csv) the variant had a mixed effect. With the startup rule, DA62 landing gained 65 correct labels but departure lost 34. Keep the earlier head as the reference.

```powershell
python -m airwatch.paint_pairs PolPairs811 --base FullHDStep811 TwinHDStep811 --variant HDPol811
python -m airwatch.paint_pairs PolPairs720811 --base TrafficStep811 --variant PaintPol811
```

Each comparison requires the same scene clock and associated track IDs. Only the primary outline head changes. The CSV counts output changes between stock and the repeated stock render separately from changes between stock and the three other finishes. A transition to or from an unanswered frame also counts as a change. Use the single-repeat denominator for repeat changes and three times that denominator for paint changes.

### Retaining a recent classification

The [offline threshold screen](metrics/retention_screen_811.csv) tests a lower margin only when the same candidate has already had five accepted calls. A change of candidate, a tracking gap over 0.35 seconds, or 1.5 seconds without a strong decision clears support. A weaker decision cannot extend the window. The model must still see a current silhouette and pass the motion, overlap, width and early confidence checks. Detections and estimated bearing are unchanged.

The experimental `--retain` option uses a margin of 0.10 after confirmation. It requires `--startup-margin --clutter-check`, a history of at least 3.5 seconds and no separate hit threshold. On the saved development decisions, this setting recovered 43 correct blue DA42 departure labels at Full HD with no added wrong primary calls. It recovered no labels on Full HD DA62 departures. Correlated estimates from one track do not provide independent confirmation.

```powershell
python -m airwatch.retention Retention811 TrafficStep811 FullHDStep811 TwinHDStep811 HDPol811
```

Use `--verify` with a corresponding direct replay name to check the predicted 0.10 behavior on every saved track. The [direct departure run](metrics/retention_hd_811.csv) matched all 6033 saved observations. Correct primary labels increased to 4367 of 5400, with zero wrong, 924 withheld and 109 missed. All five DA42 finishes were now correct together on 326 of 540 ticks, up from 283. DA62 remained at 310. Under concurrent load, 37 frames exceeded the CPU time budget and the largest clip p95 was 32.34 ms. These are exploratory results on the flights used to choose the rule.

```powershell
python -m airwatch.retention VerifyRetention811 FullHDStep811 TwinHDStep811 --verify RetainHD811
```

The [direct landing replay](metrics/retention_landing_811.csv) matched the offline screen on 6,683 observations including secondary tracks. Full HD correct primary classifications rose from 4,571 to 4,696 of 5,400. There were 622 abstentions, 82 misses and zero wrong primary calls. The slowest clip had a compute p95 of 18.67 ms and no frame exceeded 33.33 ms in this run. These timings exclude decode. Across departures and landings, 9,063 of 10,800 target frames were correct. All five finishes were simultaneously correct on only 170 of 540 DA42 landing ticks and 394 DA62 ticks.

The [paint breakdown](metrics/hd_paint_limits_811.csv) shows why a general reduction in the confidence threshold is risky. During the blue DA42 landing the system located the target on 531 frames, with median angular error of 0.010°. It answered correctly on 170 frames, versus 527 in stock paint. Of 361 abstentions, 303 had a correct leading candidate, 57 had a wrong one and one had no candidate. All 57 wrong candidates had margins below 0.10. In the interval from 0.10 up to 0.18, another 224 correct candidates were withheld. This is one synthetic trajectory and finish. We use the candidates to diagnose errors only.

On the [other development recordings](metrics/retention_transfer_811.csv), startup checks plus retention changed heavy rain primary results from 4,934 correct and one wrong to 4,965 correct and zero wrong in 5,347 frames. M4 lost 28 correct labels and M6 gained 36. [Secondary aircraft](metrics/retention_secondary_811.csv) still had four wrong calls in rain. M4 secondary errors fell from three to zero. These tradeoffs remain relevant when choosing a model for a crowded view.

```powershell
python -m airwatch.retention VerifyLandRetention811 HDLand811 --verify RetainLand811
python -m airwatch.paint_limits Limits811 RetainHD811 RetainLand811
python -m airwatch.track_audit --name weather/RetainWeather811
python -m airwatch.replay_delta RetainWeatherDelta811 TrafficReplayMix811 RetainWeather811 --groups WX_Heavy M4 M6
python -m airwatch.secondary_delta RetainSecondary811 TrafficReplayMix811 RetainWeather811
```

### Paced playback

Use the same frozen recognition settings on 30 Hz recordings. The steady run attempts all 540 exposures per clip. The periodic run skips every fifth frame and the burst run skips 12 consecutive frames every three seconds. Each run resets the tracker. The reader still advances through compressed video in order. Once the next exposure is due it skips inference on the stale frame. Injected losses are counted first, separately from stale frames. A delivered answer can still arrive late.

```powershell
python -m airwatch.paced_replay PacedHD811 --coats blue white stock --patterns steady periodic burst
```

The output includes one row per scheduled exposure, the model file hashes and a summary by clip and loss pattern. Age runs from the scheduled exposure through local decode and inference. The 33.33 ms deadline includes first-frame processing. It excludes loading the model, opening the file, live rendering, transport, scoring and display. The scorer only receives reference labels after inference on the entire clip. Compare on-time correct answers against all scheduled exposures to include the cost of dropped frames.

Use separate run names for the 720p reference, Full HD, and the portable OpenCV detail detector. The first input to each report acts as the reference. The silhouette networks use OpenCV in both cases. The machine running the benchmark must have the original recordings to verify the camera and scene clock.

```powershell
python -m airwatch.paced_replay Paced720811 --edge 1280 --coats blue white stock --patterns steady periodic burst
python -m airwatch.paced_report PacedEdge811 Paced720811 PacedHD811
python -m airwatch.paced_replay PacedCV811 --backend opencv --coats blue white stock --patterns steady periodic burst
python -m airwatch.paced_report PacedBackend811 PacedHD811 PacedCV811
```

The report checks the stored counts, event timing, camera alignment, scene times, trial sets and weight hashes. Read the baseline and control columns together. Each run is compared to its own steady playback. Later runs are also compared to the first run with the same loss pattern. Times are pooled across processed exposures. The paired angle percentiles use only targets found in both runs. Gained and lost correct counts use exposures processed in both runs, while dropped correct counts describe baseline successes skipped in the comparison. Label changes include transitions to or from an unanswered frame.

### Matched resolution and deadlines

The [paired benchmark](metrics/paced_resolution_811.csv) covers 12 clips per sensor with matching calibration, model weights, scene times and loss schedules. With steady input, Full HD delivered 251 more correct labels by the deadline per 6,480 scheduled frames. The 95th percentile of bearing error fell by 10.2% on the 6,312 exposures localized at both resolutions. Processing one recorded camera at Full HD added 8.01 ms to p95 age under concurrent load.

| Native sensor | Correct on time | Wrong | Withheld | Missed | Paired angle p95 | Compute p95 | Replay age p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1280 × 720 | 4,880 | 0 | 1,439 | 161 | 0.02699° | 12.47 ms | 14.72 ms |
| 1920 × 1080 | 5,131 | 0 | 1,230 | 118 | 0.02422° | 18.23 ms | 22.73 ms |

One additional correct Full HD answer arrived late. The [per-clip comparisons](metrics/paced_pairs_811.csv) show 495 gains and 243 losses before applying deadlines. The blue DA42 departure accounted for 235 gains alone. All three DA62 landing clips had worse paired bearing error at Full HD. With 400 ms interruptions wrong labels fell from 138 to 98, leaving a serious tracking issue.

The [original render logs](metrics/paced_capture_811.csv) record Full HD delivery at 29.99–30.00 fps with only the first eye enabled. Its clip-level p95 frame age was 40.97–42.35 ms before recognition. The older 720p captures delivered 16.07–30.00 fps with a different camera configuration and concurrent workload. These recordings support matched scene-time recognition comparisons. Isolating the rendering cost of resolution requires a new controlled capture with the same eyes and load. Neither these timings nor the single-camera replay establish six-feed real-time performance.

### Reviewing the matched clips

Generate a 13-second comparison with the following command. The two views are stacked so both can use the full width of the video. The 720p crop is enlarged three times and the Full HD crop twice. Both show the same angular region. Each crop stays fixed throughout its shot. The source credit strips remain visible. The optional encoding limit reduces CPU contention while keeping playback at 30 fps.

```powershell
python -m airwatch.resolution_review ResolutionReview811 --max-fps 6
```

Open `Results/Recognition/weather/ResolutionReview811/KDAB_resolution.mp4`. The header identifies the simulated aircraft for review. Each estimate comes from the corresponding stored replay. Type withheld means the system localized the aircraft and declined to identify it. During injected outages the skipped image area stays blank. Replay age includes scheduled playback, decoding and recognition.

| Time | Scene | What to check |
| --- | --- | --- |
| 0–4 s | Blue DA42 departure | Full HD accepts the type while 720p withholds it. |
| 4–8 s | Blue DA62 landing | Full HD temporarily withholds the type while 720p retains it. |
| 8–13 s | Stock DA62 landing | Both sensors misidentify the DA62 as a DA42 after a 400 ms gap. |

These excerpts were selected to show contrasting outcomes. Use the full matched benchmark for rates. Individual rain streaks differ between renders.

### Short camera interruptions

The default tracker expires after 350 ms. Skipping 12 consecutive exposures at 30 Hz leaves 433 ms between measurements. In the Full HD burst trial the stock and white DA62 each acquired a new track that briefly accepted DA42 during landing. This motivates a separate experiment.

```powershell
python -m airwatch.paced_replay PacedBridge811 --bridge-gaps --coats blue white stock --patterns steady periodic burst
python -m airwatch.paced_report PacedGap811 PacedHD811 PacedBridge811
```

This opt-in replay setting allows association across a 350–450 ms camera gap only when the track was measured at the previous camera exposure. It requires a stable motion fit, one isolated detection close to the predicted center with similar width and no competing track. It preserves the track's outline history and leaves the stricter 350 ms expiry for relaxed classification margins in place. It emits nothing during the gap. A newly arriving lookalike on the same path could still be misassociated. Check crossings and secondary tracks before using it in other settings.

The [Full HD run](metrics/paced_hd_811.csv) used 12 synthetic heavy rain recordings with both Diamonds, stock, white and blue finishes, and both flight phases. The Windows laptop also had training and evaluation work in progress. Each pattern had 6,480 scheduled observations.

| Pattern | Processed | Correct by deadline | Wrong | Withheld | Missed | Late | Age p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Steady | 6,480 | 5,131 | 0 | 1,230 | 118 | 1 | 22.73 ms |
| Every fifth frame lost | 5,184 | 4,228 | 0 | 859 | 94 | 4 | 22.52 ms |
| 400 ms outages | 5,616 | 3,350 | 98 | 1,811 | 357 | 0 | 22.08 ms |

Late counts can overlap the classification outcomes. All drops in this run were injected. Even though the burst test processed more frames than the periodic test, it delivered 878 fewer correct answers on time. At the common delivered exposures the burst test lost 1,453 previously correct answers and gained 376. It also skipped 705 previously correct exposures. Headline latency alone would miss this failure.

The [recovery audit](metrics/outage_hd_811.csv) examines six post-interruption windows per clip and the same time windows in steady playback. Each ends before the next interruption or at clip end. All 72 interrupted windows had a new target track ID. Five consecutive on-time correct labels on one track arrived within the first second of 44 windows, versus 61 in steady playback. Median time from scheduled resumption through processing the fifth answer was 521 ms among the 57 interrupted windows that reached this criterion. The other 15 windows are censored. Two DA62 landing windows account for all 98 wrong calls, including 51 consecutive wrong answers in one window.

```powershell
python -m airwatch.outage_report OutageHD811 PacedHD811
python -m airwatch.outage_report OutageCompare811 PacedHD811 Paced720811 PacedCV811 PacedBridge811
```

### Sensitivity to the training seed

The [summary](metrics/seed_stability_811_813.csv) and [per-seed counts](metrics/seed_counts_811_813.csv) compare six training configurations on the same ten heavy rain development clips. Each configuration has 5,347 visible primary exposures per seed. The evaluator uses the `timed` sweep and 1.2 seconds of history. These trials use different settings from the paired outline model in the paced tests. They measure variation across training runs on fixed recordings. Each of the two Diamond maneuvers has just one clip per aircraft.

| Configuration | Mean correct | Mean wrong | Mean missed | Mean withheld | DA62 landing correct range |
| --- | ---: | ---: | ---: | ---: | ---: |
| Detect | 75.86% | 3.25% | 5.05% | 15.83% | 70.71–79.48% |
| Standard | 84.51% | 2.50% | 5.05% | 7.94% | 11.19–64.93% |
| Balanced | 85.90% | 1.07% | 5.05% | 7.97% | 49.81–69.40% |
| Twin | 83.44% | 1.32% | 5.05% | 10.20% | 46.83–63.81% |
| Unpaired | 84.96% | 2.11% | 5.05% | 7.88% | 46.08–60.07% |
| Wide | 85.92% | 1.51% | 5.05% | 7.52% | 55.41–63.06% |

Balanced and Wide have nearly identical overall coverage of correct labels. Balanced has fewer errors on average, but still answers incorrectly on 9.89% of the DA62 landing exposures. Detect has the most correct DA62 landing labels and the highest overall error rate. Keep both class-specific and overall results when screening future configurations.

```powershell
python -m airwatch.seed_stability Seed811to813 --seeds 811 812 813
```

Omitting `--seeds` uses the intersection of completed seeds across the selected families. The tool checks the follower's completion records, model selections, clip identities, visible counts, evaluation settings and reported outcomes before combining results.

### Paint changes across seeds

The [paired summary](metrics/paint_stability_811_813.csv) and [individual probes](metrics/paint_probes_811_813.csv) use the same three seeds, both Diamond aircraft and both maneuvers in heavy rain. The paint experiment processes every third exposure. Red, blue and white change approximate tail luminance. Neutral and striped variants affect the body. These image edits test sensitivity to contrast. The rendered material tests above address the physical scene separately.

Each changed output is either a newly answered exposure, a lost answer, or a different accepted label. The switch rate counts only exposures answered on both versions. Each family has 6,516 tail and 4,344 body comparisons, reusing the same original clips. Rain columns in the CSV refer to the separate full-rate evaluation. In its overall row, that evaluation covers all five aircraft.

| Configuration | Tail output changed | Tail label switched when both answered | Body output changed |
| --- | ---: | ---: | ---: |
| Detect | 34.38% | 12.46% | 33.38% |
| Standard | 26.23% | 1.13% | 30.73% |
| Balanced | 19.55% | 0.31% | 24.17% |
| Twin | 20.75% | 0.17% | 26.84% |
| Unpaired | 24.85% | 3.40% | 27.37% |
| Wide | 18.22% | 0.40% | 25.41% |

The DA62 illustrates why switch rates alone are misleading. Wide seed 812 had zero type switches on the white tail landing, yet it gained 80 calls and lost 11 of the original calls in 181 exposures. The number of correct labels rose from 59 to 138. Even a gain this large indicates sensitivity to paint.

```powershell
python -m airwatch.paint_stability PaintSeeds811to813 --seeds 811 812 813
```

#### Fourth training seed

```powershell
python -m airwatch.seed_stability SeedFour814 --seeds 811 812 813 814
python -m airwatch.paint_stability PaintFour814 --seeds 811 812 813 814
```

Across [four seeds on the same ten heavy rain clips](metrics/seed_stability_811_814.csv), Wide now averages 86.43% correct and 1.37% wrong per visible frame. Balanced averages 85.90% correct and 1.26% wrong. Both miss 5.06%. The remaining 7.14% for Wide and 7.78% for Balanced are abstentions. These comparisons vary training randomness on fixed synthetic trajectories.

In the [paired image perturbations](metrics/paint_stability_811_814.csv), Wide changes its answer on 1,561 of 8,688 tail edits, including 17 switches on 5,748 jointly answered exposures. Balanced changes 1,711 answers with 14 switches on 5,691 jointly answered exposures. Body edits cause more switches, 156 of 4,068 joint calls for Wide and 132 of 4,081 for Balanced. A missing answer counts as a change when the other image receives a type. These probes modify image pixels. The separate stepped renders below change body materials in the scene.

### Persistent low margins

The [offline screen](metrics/sustained_margin_811.csv) asks whether extra answers would be reliable after an uninterrupted run of the same leading candidate. It considers current scores with a margin from 0.10 up to 0.18, at least 12 direct observations, sufficient width and no current motion or overlap veto. A gap exceeding 150 ms resets the run. The prior count excludes answers already released by the lower retention threshold. The table contains additions only.

With a 1.5 second wait and no prior strong answer required, the screen introduced 20 wrong answers on the white DA62 departure and 14 on secondary aircraft during a heavy rain departure. With a three-second wait and at least five strong answers, it proposed 146 additional correct labels on the blue DA42 landing, 49 on the white DA62 landing and 15 on the heavy rain DA62 landing. It proposed no extra wrong answers in these development clips. These are correlated observations used to explore thresholds. Direct replay, time-to-answer and interrupted-camera checks are still needed before adopting this policy.

```powershell
python -m airwatch.sustained_margin Sustain811 --paint RetainHD811 RetainLand811 --weather RetainWeather811
```

The experimental `--sustain` option uses the three-second, five-strong-answer rule. It is available for a single detail view in live analysis, file scoring, stepped material trials and paced replay. It requires retention and its existing safeguards. A decision released this way has `sustained=true` and cannot count as another strong answer for either rule. Only a current direct detection can gain a new answer. A change of leading candidate, a clutter veto, an undersized target or a gap over 150 ms clears support. The duration refers to an unchanged leading candidate, which can persist even when its score is low.

Use the same model files and analysis settings in both passes. The following commands assume the baseline runs named above already exist. The verifier compares the camera clock, evidence, output and decision flags for every saved observation including secondary tracks. Its two counts are observations checked and additional labels released.

```powershell
$r = "Results/Recognition/weather"
$common = @("--weights","$r/Robust811/detail.onnx","--segment","$r/Edge811/mask.onnx","--outline","$r/TrafficMix811/outline.onnx","--pair","$r/Standard811/mask.onnx","$r/Standard811/outline.onnx","--backend","cpu","--sweep","rank","--crop-mode","polarity","--history","6","--recheck","--clutter-check","--startup-margin","--retain","--sustain","--save")
python -m airwatch.material_cadence SustainLand811 --stepped --hz 30 --skew-ms 2 --edge 1920 --reference-gates --phases landing @common
python -m airwatch.material_cadence SustainHD811 --stepped --hz 30 --skew-ms 2 --edge 1920 --reference-gates --phases departure @common
python -m airwatch.score --name weather/SustainWeather811 --groups WX_Heavy M4 M6 --stride 1 @common
python -m airwatch.track_audit --name weather/SustainWeather811
python -m airwatch.sustained_margin SustainVerify811 --paint RetainHD811 RetainLand811 --weather RetainWeather811 --verify-paint SustainHD811 SustainLand811 --verify-weather SustainWeather811
python -m airwatch.paced_replay PacedSustain811 --sustain --coats blue white stock --patterns steady periodic burst
python -m airwatch.paced_report PacedSustainDelta811 PacedHD811 PacedSustain811
python -m airwatch.outage_report OutageSustain811 PacedHD811 PacedSustain811
```

The direct replay matched the three-second screen on every saved track. In the [Full HD paint trials](metrics/sustain_limits_811.csv) it added 146 correct answers for the blue DA42 landing and 49 for the white DA62 landing. Across 10,800 visible target exposures there were 9,258 correct answers, zero wrong answers, 191 misses and 1,351 abstentions. Of those abstentions, 324 had a wrong leading candidate and 20 had none. Lowering the acceptance threshold indiscriminately would expose these errors.

The [weather replay](metrics/sustain_delta_811.csv) added 15 correct DA62 landing answers in heavy rain, bringing the primary total to 4,980 of 5,347. The remaining 276 abstentions and 91 misses include no incorrect published primary types. The worst per-clip p95 processing time was 17.19 ms on the Windows CPU, excluding decode and capture. M4 and M6 primary counts were unchanged. [Secondary outcomes](metrics/sustain_secondary_811.csv) also stayed unchanged, including four wrong answers among 55 secondary calls in heavy rain. These are development results on repeated simulations.

The [paced Full HD replay](metrics/sustain_paced_811.csv) included 12 blue, white and stock clips at 30 Hz. With uninterrupted input the sustained rule increased timely correct answers from 5,131 to 5,326 of 6,480 slots. Its 5,327 correct answers included one late answer. It also had 1,035 abstentions, 118 misses and no incorrect answers. The p95 replay age including decode was 22.97 ms, versus 22.73 ms for retention alone. The p95 angular error stayed at 0.02422°. These ages exclude camera capture and transport.

Dropping every fifth exposure left 5,184 processed slots and yielded 122 additional correct labels. In the [400 ms outage test](metrics/sustain_outages_811.csv) the sustained rule did not change any decisions. Both versions made 98 wrong calls and recovered five timely correct answers in the first 30 slots of 44 of 72 recovery windows. Outages interrupt the history needed for this rule.

### Measuring sensitivity to paint

```powershell
python -m airwatch.replay_delta SustainDelta811 RetainWeather811 SustainWeather811 --groups WX_Heavy M4 M6
python -m airwatch.secondary_delta SustainSecondary811 RetainWeather811 SustainWeather811
python -m airwatch.paint_limits SustainLimits811 SustainHD811 SustainLand811
python -m airwatch.paint_response PaintResponse811 SustainHD811 SustainLand811
```

The [paint comparison](metrics/paint_response_811.csv) measures the score for the reference Diamond minus the score for the other Diamond. Only the evaluator knows which model is correct. A negative difference means the other twin leads. For each finish, subtract the original stock difference at the same instant, then take the median. The common subset requires a candidate for every finish. The direct subset additionally excludes any instant when a finish used a recovered box. These subsets include withheld answers. The published scores still reflect earlier track history.

| DA42 maneuver | Common instants | Blue median shift | Second stock median shift | Direct instants | Blue direct shift |
|---|---:|---:|---:|---:|---:|
| Departure | 509 | −0.451 | +0.017 | 240 | −0.444 |
| Landing | 528 | −0.453 | +0.010 | 487 | −0.452 |

On landing, both stock renders correctly identified the DA42 at 526 instants. Blue answered 316 of those correctly and abstained on 210, with no misses in that subset. The other twin led on 57 of the 528 common instants for blue. The large shift persists when all five current boxes are direct detections. This leaves open effects from previous tracking, crop placement, silhouette extraction and classification. The repeat control measures variability for one stock rerender. These clips cannot establish livery independence.

#### Next development comparison

The existing segmenter scales both high-pass luminance and motion by the inverse of high-pass contrast. Changing paint can therefore rescale motion even when the measured motion image stays fixed. The following plan fixes the comparison before inspecting the altered segmenter. Its development targets were selected using the results above.

1. Take one global median of `rms(motion) / max(3, std(highpass))` on unaugmented central 96 × 56 training crops with nonzero motion. Use only LocalTrain, LocalSurface, WX_Dry, WX_Rain and WX_Showers. Keep the existing 7 × 7 replicated-border filter. Preserve a zero channel when motion is absent.
2. Compare the original input with `0.55 * motion / max(3, rms(motion) / median)`. Keep the luminance plane, polarity convention, float32 input and clipping fixed. Change only the primary segmenter first. Hold detector, secondary network, outline heads, tracking and decision thresholds fixed.
3. To isolate segmentation, apply identical stock detection windows to the other renders at the same times. Compare centered mask overlap and individual head score shifts with the stock repeat. Only scoring may select target tracks. These transferred windows are diagnostic and cannot count as live detections.
4. For any promising change, independently replay each finish with its own detector windows. Compare all-finish coverage, abstentions, wrong types, misses, secondary calls and CPU timing. Include heavy rain and both older development groups. Do not promote a gain from the two blue DA42 passes alone. Keep the reserved weather clips sealed during this comparison.

The [motion calibration](metrics/motion_calibration_811.json) gives 0.6425966959300031 across 4,860 crops from 50 training clips. The report records the raw patch digest for every clip. The dedicated comparison recomputes this value locally and checks the manifest. The default segmenter keeps its original contrast scaling.

```powershell
python -m airwatch.motion_calibration MotionCal811
python -m airwatch.mask_transfer MaskTransfer811 SustainHD811 SustainLand811 MotionCal811
```

The transfer diagnostic samples every fifteenth exposure starting at frame 15. It reconstructs the original motion residual from the full intervening frame sequence. Both primary variants and the original secondary network see each stock track window, including other aircraft and clutter. The evaluator then selects the matched stock target. For each stock and finish pair it measures the intersection over union of the centered binary silhouettes and the instantaneous difference between the two Diamond scores. Each row includes the number of usable pairs per branch. The reported medians require nonempty silhouettes from all three branches on both images. A high overlap with stock measures consistency and does not guarantee an accurate outline.

The [transferred-window results](metrics/mask_transfer_811.csv) show how much sensitivity survives even with an identical crop. On the blue DA42 landing the median shift in the primary DA42 minus DA62 score was −0.721. Scaling motion independently reduced the shift to −0.536. The DA62 still led on 16 of 35 usable exposures, down from 18. On departure the shift worsened from −0.447 to −0.553 on 32 common exposures. The secondary model had smaller shifts on these blue cases, but still favored the wrong Diamond on 12 of 35 landing and six of 32 departure exposures. These are instantaneous comparisons before the tracker decides whether to answer. Keep the original scaling as the baseline.

#### Direct replay protocol for the motion experiment

The optional `--motion-scale` value applies only to the primary silhouette network. It works with the single-camera analyzer, offline scores, stepped paint trial and paced replay. Omitting the option reproduces the original preprocessing. Use the `$common` arguments defined in the sustained replay above. These commands describe a follow-up experiment and have no effect on the saved baseline.

```powershell
$scale = (Get-Content "$r/MotionCal811/motion.json" -Raw | ConvertFrom-Json).motion_scale
$motion = $common + @("--motion-scale", $scale.ToString("R", [cultureinfo]::InvariantCulture))
python -m airwatch.material_cadence MotionLand811 --stepped --hz 30 --skew-ms 2 --edge 1920 --reference-gates --phases landing @motion
python -m airwatch.material_cadence MotionHD811 --stepped --hz 30 --skew-ms 2 --edge 1920 --reference-gates --phases departure @motion
python -m airwatch.motion_delta MotionPaintDelta811 MotionCal811 --base SustainHD811 SustainLand811 --variant MotionHD811 MotionLand811
python -m airwatch.score --name weather/MotionWeather811 --groups WX_Heavy M4 M6 --stride 1 --opencv-threads 1 @motion
python -m airwatch.track_audit --name weather/MotionWeather811
python -m airwatch.replay_delta MotionWeatherDelta811 SustainWeather811 MotionWeather811 --groups WX_Heavy M4 M6
python -m airwatch.secondary_delta MotionSecondary811 SustainWeather811 MotionWeather811
```

The material comparison verifies matching settings, recorded times, track IDs, box geometry, anchor rays and recheck flags across the entire scene before comparing published labels. Its all-finish count requires a correct label on every render of a given instant. A change in that metric can differ from the change in total correct answers.

#### Paired foreground training

```powershell
python -m airwatch.paired_masks Pair811 --seed 811 --epochs 9 --consistency 1
```

This experiment trains two segmenters with the same initialization, tensors, minibatch order and optimizer schedule. Both see 16 original and 16 repainted views per full batch, with the same geometry, blur, noise and contrast polarity within each pair. Nine epochs at two views per example give the same number of input images per model as 18 single-view epochs. The last partial batch affects the number of optimizer updates.

Both models learn from Dice and boundary-weighted binary cross entropy. The contour model adds the mean squared disagreement of the two foreground probabilities within a three-pixel morphological boundary band, normalized separately for each pair. The control uses zero weight on that term. Only the five training groups may be used. The run records hashes of the initial parameters, training batches and final ONNX model plus training losses in each arm's `segment.json`. Each export is compared with PyTorch on a fixed input using OpenCV DNN.

Feathered luminance replacement and scaled motion approximate a repaint. The projected mask can still supply boundary cues. Compare the two arms with the same frozen detector, outline classifier, secondary pair and policy on physical material renders and heavy rain. A comparison against Edge811 alone would confound the new training loss with the different augmentation.

After training, use the following commands for the controlled replay.

```powershell
python -m airwatch.contour_replay Pair811
python -m airwatch.contour_replay Pair811 --execute
```

The first command prints the plan. The second requires fresh output names and runs one job at a time. It checks the shared initial parameters, training batch digest, clip set and exported mask hashes. The detector is Robust811, the primary type classifier is TrafficMix811 and the secondary silhouette model is Standard811. The six-second history, startup checks, retention, sustained decision rule and primary polarity setting remain fixed. The experiment reverses execution order for departures. Measure any timing differences against background load.

The local `Pair811Comparison` directory stores the training and model manifest, per-clip timings and scores, common exposure results across all five material finishes, and the weather and secondary comparisons. Both arms must reproduce the same detections, track geometry and clocks before comparing decisions. An increase in correct answers can hide a regression on a particular finish. Inspect both the all-finish counts and per-clip misses, wrong answers and abstentions. Keep the two reserved weather groups out of this comparison.

Run `python -m airwatch.contour_baseline Pair811` after the head-to-head replay to compare each arm separately against the earlier Edge811 segmenter. The script checks the training receipt, fixed model hashes in the material runs, identical primary and secondary tracking geometry and the saved weather settings. The original weather summary records the secondary weights but lacks full primary weight provenance. Its two OpenCV threads also differ from the newer single-thread replay. Treat weather comparisons against that older run as descriptive. Use the two matched, freshly trained models to assess the contour loss itself.

#### Results for paired training

The [Full HD paint replays](metrics/contour_paint_811.csv) contain 10,800 exposures. Each model missed 191 and published zero wrong primary types. The all-correct column counts the 2,160 scene times when each of the five renders could be checked together. They comprise stock, white, blue, red and a second stock render. [Heavy rain](metrics/contour_weather_811.csv) contains 5,347 primary exposures with 91 misses and zero wrong primary labels per model. The Diamond subset includes 1,066 DA62 exposures.

| Foreground model | Paint correct | Paint abstentions | All five correct | Rain correct | Rain abstentions | Rain DA62 correct |
|---|---:|---:|---:|---:|---:|---:|
| Edge811 | 9,258 | 1,351 | 1,372 | 4,980 | 276 | 832 |
| Paired control | 9,436 | 1,173 | 1,532 | 4,908 | 348 | 760 |
| Paired contour loss | 9,408 | 1,201 | 1,424 | 4,928 | 328 | 801 |

The [matched training comparison](metrics/contour_paired_811.csv) shows a tradeoff. Adding contour consistency improved all-five DA62 landing coverage from 398 to 445 ticks but reduced DA42 departure coverage from 421 to 297. The [per-clip breakdown](metrics/contour_clips_811.csv) includes both phases. Keep Edge811 as the heavy-rain reference while testing the paired control on further seeds.

Among [479 localized secondary aircraft exposures in heavy rain](metrics/contour_secondary_811.csv), correct and wrong counts were 51 and 4 for Edge811, 237 and 2 for the control, and 240 and 3 for contour. The [secondary records](metrics/contour_secondary_clips_811.csv) attribute the entire net increase in correct calls to a single DA62 in the background of a C172P departure. Both new models still misidentified a background A320neo in a B739 landing. The control also published one unexplained M6 call. Counts across frames on one trajectory offer little evidence of generalization.

#### Paint effects on matched evidence

Run `python -m airwatch.contour_sensitivity Pair811` to produce the [matched Diamond comparison](metrics/contour_sensitivity_811.csv). The first analysis uses the same 5,901 repainted exposures for every model. Both stock renders must receive the correct type from all three models. Edge811 classified 5,118 correctly, the control 5,290 and contour 5,225. Each missed 13 with zero wrong calls. The selection favors easier stock views, so use the full counts above to assess coverage.

The second analysis uses ticks with a signed score for both Diamonds across all 15 combinations of model and render. Each margin is the true type score minus the other twin's score. Subtract the midpoint of the two stock margins to measure paint shift. The direct subset excludes any tick with a localized recovery in any render. A reversal means both stock margins favor the correct twin and the paint margin favors the other twin. Withholding a weak answer can keep these reversals out of published classifications.

On 485 direct blue DA42 landing ticks all stock margins were positive. Reversals fell from 50 for Edge811 to 5 for control and zero for contour. Median margin shifts were still −0.466, −0.360 and −0.403 respectively. The median absolute difference between the two stock renders was 0.020, 0.005 and 0.012. Blue DA62 departures showed the opposite concern. Reversals rose from 8 of 357 positive stock pairs to 12 of 360 and 13 of 361. The evidence still depends on livery.

#### Repeating the contour comparison

Repeat both paired training and controlled replay with matching identifiers and seed numbers, such as `Pair812` with `--seed 812` and `Pair813` with `--seed 813`. Keep the earlier detector, two downstream type heads and secondary segmentation network frozen. Use the following command once all three comparison manifests exist.

```powershell
python -m airwatch.contour_stability PairedSeeds813 --seeds 811 812 813
```

The report verifies the training and model receipts, distinct initialization and minibatch hashes, equal clip sets, settings and loss weights, and consistent outcome totals. It also reconciles each of the 20 material clips with its aggregate. The output `counts.csv` retains seed-level results and `summary.csv` shows mean counts, paired differences and their ranges. Each delta equals contour minus control. A positive delta for wrong answers is a regression. Primary and secondary counts have separate denominators. Repeated training on fixed recordings measures training variation only.

#### Continuous answers across paint changes

```powershell
python -m airwatch.finish_continuity ContinuityLand811 SustainLand811 Pair811ControlLand Pair811ContourLand MotionLand811
```

The [landing comparison](metrics/finish_continuity_land_811.csv) matches 540 ticks per run across stock, white, blue, red and repeated stock. Every tick in a successful window must have the correct published type on all five passes. The first time is the end of the earliest such window, measured from the first exposure. Windows overlap. An internal gap is bounded by two all-correct ticks and excludes startup and trailing gaps. A wrong answer takes precedence over a miss when categorizing failures. An abstention-only tick has localization on all five passes and at least one withheld type.

| DA62 landing | All correct ticks | Longest internal gap | Complete 30-frame windows out of 511 |
|---|---:|---:|---:|
| Original sustained decision | 420 | 96 frames | 333 |
| Paired control | 398 | 123 frames | 260 |
| Paired contour loss | 445 | 70 frames | 299 |
| Separately scaled motion | 513 | 6 frames | 453 |

Across these four DA62 trials there were no published wrong labels and each had nine ticks with at least one missed detection. Separately scaling motion reduced abstention-only ticks from 111 to 18. The DA42 landing improvement was smaller, from 277 to 288 complete 30-frame windows. The paired control reached 291 and produced its first five-frame run after 4.80 seconds, compared with 7.20 seconds for separately scaled motion. These comparisons cover one simulated landing per type. They do not establish a preferred setting for departures or other conditions.

For the [corresponding departures](metrics/finish_continuity_departure_811.csv), use the following command.

```powershell
python -m airwatch.finish_continuity ContinuityHD811 SustainHD811 Pair811ControlDeparture Pair811ContourDeparture MotionHD811
```

On the DA62 departure, separate motion scaling increased complete 30-frame windows from 188 to 253 while the count of individual all-correct ticks moved only from 310 to 311. Internal gaps fell from four to one, but the longest gap grew from 29 to 32 frames. On the DA42 departure, complete windows increased from 95 to 119. The longest internal gap still lasted 137 frames, over four seconds at 30 Hz.

In the [20-clip comparison](metrics/independent_paint_811.csv), separate motion scaling changed 183 exposures to correct answers and lost 13 previously correct answers. It raised the total from 9,258 to 9,428 correct, with 191 missed, 1,181 withheld and zero wrong. Correct classifications across all five renders increased from 1,372 to 1,502 of 2,160 aligned ticks.

The [individual passes](metrics/independent_clips_811.csv) show how concentrated this gain was. Blue and white DA62 landings contributed 70 and 40 additional correct labels respectively. The DA62 departure gained 24 on the repeated stock render but lost two on the first stock render and three on red. The blue DA42 departure still trailed stock by 170 answers. Treat the recorded timings as load diagnostics because the laptop switched to battery during the replay.

On the [separate weather development clips](metrics/independent_weather_811.csv), the same change reduced heavy rain correct answers from 4,980 to 4,976 of 5,347. Both runs missed 91 and made zero incorrect primary calls. DA42 gained one correct answer and DA62 gained 14 but lost 19. M4 stayed at 2,585 correct. M6 fell from 2,625 to 2,623 and introduced two unexplained calls. The matched audit verified that track coordinates and clocks stayed fixed across 12,892 observations.

The [secondary matches](metrics/independent_secondary_811.csv) in heavy rain went from 51 to 50 correct out of 479 localized observations. All four wrong secondary calls persisted on the [B739 landing clip](metrics/independent_secondary_clips_811.csv). M4 gained four correct secondary labels and M6 gained five. Keep independent motion scaling experimental given these mixed results.

### Detector backend comparison

Keep weights and the two silhouette classifiers fixed. Change the detail detector between ONNX Runtime CPU and OpenCV DNN. The paired report counts differences in delivered inputs. After the first such mismatch it excludes the rest of that clip from the comparison of identical delivery histories. A change of answer availability is distinct from switching the predicted type. The angular comparison is the absolute difference between the two errors relative to the reference ray. It does not measure the separation between the estimated rays.

```powershell
python -m airwatch.backend_agreement Agreement811 PacedHD811 PacedCV811 --evidence Limits811
python -m airwatch.backend_probe DetectorProbe811
```

The optional evidence file contributes baseline margins only after the separate direct replay reproduces the frame times, associated track IDs, accepted labels and outcomes for every steady exposure. Neither the detector nor the classifier receives those results.

The [numerical probe](metrics/detector_probe_811.csv) uses a fixed selection of first-pass windows at frames 16, 24 and 32 of four blue Diamond Full HD clips. Each batch is byte-identical at the two detector inputs. On this Windows laptop, the raw outputs differed slightly in all 360 windows. The largest logit difference was 0.00000763. Both implementations kept the same 30 proposals at the background threshold. The largest center adjustment difference was 0.000013 pixels. This limited check covers the first pass only. Small differences may affect subsequent crops and temporal decisions.

On an Apple Silicon machine with the same model and recordings, run the probe with `--backend coreml` and use a fresh output name. The provider must be available in the local ONNX Runtime build. Check the recorded providers and compare window digests before comparing results. These Windows measurements do not predict Mac performance.

In the [Full HD backend comparison](metrics/backend_paced_811.csv) the two detectors consumed identical exposure sequences. OpenCV DNN had a steady p95 replay age of 24.60 ms versus 22.73 ms for ONNX Runtime CPU. Both runs shared the machine with training. A short single-threaded video export also overlapped part of the OpenCV run. Use these as loaded-system observations. ONNX Runtime CPU remains the Windows reference.

Across all three playback patterns the [agreement audit](metrics/backend_agreement_811.csv) counted 17,280 common processed frames. All 12,796 jointly answered exposures had identical type predictions, including 98 errors after interruptions. OpenCV gained 17 answers and lost 15. Both backends delivered 12,709 correct answers by deadline. The [four changes in answer availability during steady playback](metrics/backend_differences_811.csv) all had independently replayed baseline margins within 0.0024 of the 0.18 cutoff. This suggests sensitivity near the boundary. The saved data do not establish which individual operation caused the change.

### First exposure after an outage

The motion filter compares each frame with a frame close to 185 ms in the past. After a 433 ms camera gap the nearest timestamp to that target is the current exposure itself. Subtracting the image from itself produces a zero residual. This explains why matching only the first exposure after this interruption cannot restore identity.

In the [first-attempt comparison](metrics/bridge_811.csv), allowing a constrained match on the first returning exposure changed **zero** labels across 17,280 processed exposures. The [outage windows](metrics/outage_compare_811.csv) show that none of 72 interruptions retained the previous track ID. Both Full HD policies achieved five consecutive timely correct decisions in the first 30 slots after 44 of 72 interruptions. The matched uninterrupted windows reached 61 of 72. The first post-gap localization took a median 119 ms from the scheduled return, versus 19 ms with no outage. The Full HD baseline reached five timely correct decisions in 57 windows overall. The remaining 15 have no recovery time and are excluded from its reported median of 521 ms.

All 98 Full HD errors came from two DA62 landing windows beginning at frame 150. The stock finish was misidentified for 51 consecutive exposures and the white finish for 47. At 720p there were 138 errors in three affected windows. The comparison uses 12 simulated clips with six gaps per clip. Repeated observations of the same maneuver are correlated.

```powershell
python -m airwatch.paced_replay PacedBridge811 --bridge-gaps --coats blue white stock --patterns steady periodic burst
python -m airwatch.paced_report PacedGap811 PacedHD811 PacedBridge811
python -m airwatch.outage_report OutageCompare811 PacedHD811 Paced720811 PacedCV811 PacedBridge811
```

The experimental `--retry-gap` setting allows one more attempt when the first exposure after the gap produced no boxes. That attempt expires after 67 ms or 500 ms since the last measurement, whichever comes first. It needs a real detection and the same motion, isolation and size checks as the first attempt. The empty exposure receives no answer. Ambiguous matches on the first attempt cannot trigger a retry.

```powershell
python -m airwatch.paced_replay PacedRetry811 --bridge-gaps --retry-gap --coats blue white stock --patterns steady periodic burst
python -m airwatch.paced_report RetryDelta811 PacedBridge811 PacedRetry811
python -m airwatch.outage_report RetryOutage811 PacedHD811 PacedBridge811 PacedRetry811
```

In the [paced retry comparison](metrics/retry_paced_811.csv), the extra attempt recovered 517 correct primary answers and lost 307 that the first-attempt policy had answered correctly. The net gain was 210. Across the 5,616 delivered exposures with burst loss, the retry produced 3,560 correct, zero wrong, 1,814 abstained and 242 missed. Another 864 slots were intentionally skipped. The two windows that previously contained 98 incorrect DA62 landing labels had no errors in this replay. Correct coverage still fell by 50 on the blue DA62 landing and by 34 on the white DA62 landing. Steady and periodic playback yielded identical labels with and without retry.

The [post-outage audit](metrics/retry_outages_811.csv) found the same primary track ID at 56 of 72 returns. Median time to the first localization fell from 119 to 53 ms. Five timely correct decisions occurred in the first second on 45 returns, up from 44. Median time to five such answers increased from 522 to 553 ms among recoveries. The sets of recovered windows differ. Faster location recovery alone does not establish faster classification or exclude associations with the wrong aircraft.

#### All-track identity check

```powershell
python -m airwatch.outage_audit AuditGaps811 PacedBridge811 PacedRetry811
```

This offline pass reproduces each burst schedule and requires the primary track IDs, labels and ray errors to match the paced replay exactly. After inference it assigns tracks to all visible aircraft using one-to-one projected center matching. Each surviving track with two measurements at least 350 ms apart contributes one crossing. Labels can change while object identity stays the same. A crossing is unresolved if either endpoint has no unambiguous assignment. Counts of switches across the gap and identity changes anywhere in the clip are separate. The per-clip counts also include secondary, edge, duplicate and unexplained observations. No recovery times are measured during this audit.

All [56 observed crossings](metrics/gap_audit_links_811.csv) under retry linked the same primary aircraft before and after the gap. No secondary aircraft crossed a gap with a persistent track, so the test gives no evidence about secondary continuity. The [audit totals](metrics/gap_audit_summary_811.csv) show 172 correct secondary calls out of 315 secondary observations for each policy. Both had one unexplained visual call among 643 unmatched observations. This occurred in the [blue DA62 departure](metrics/gap_audit_clips_811.csv) at frame 304, when the box width rose from 161 to 295 pixels in one frame. Its type was DA62, but the projected center failed the association test. Investigate width and center stability on other clips before changing the tracker.

In the outage example, suppressing a type after a one-frame change in box width by a factor above 1.4 and center displacement above 0.15 previous widths would remove that unexplained call. On the separate sustained weather replay the same rule would suppress six associated primary calls, including four on the DA62 departure. The running tracker therefore keeps its existing behavior.

### Controlled rendering comparison

Use two take numbers on the same single-eye transfer path. The blue DA42 departure runs 720p, Full HD, Full HD, 720p. The blue DA62 landing reverses that order. The two cases were chosen because earlier results showed gains on one and losses on the other. The control checks the weather settings, lens, scene times, reference poses and delivery sequence. It records GPU readback and reader timing separately. It compares each pair of resolutions and also measures variation between repeated captures at the same resolution.

```powershell
python -m airwatch.capture_control --first 2
python -m airwatch.capture_control --capture --first 2 --score CaptureControl811
```

The first command prints the schedule. The second uses the offline Unreal command-line renderer with one active detail camera and a 30 Hz cap. A matching completed capture is reused after validation. Choose new take numbers for a fresh comparison. Rendering and recognition are measured in separate passes. A capped result near 30 fps does not indicate maximum throughput.

The local `decisions.csv` retains the frame-level scores. The `pose.csv` comparison measures absolute range, position, height and attitude errors on the same exposures where both runs correctly identify the target and return a metric estimate. Each row reports the number available on each side and their intersection. Always read these alongside the missed, abstained and wrong counts in `paired.csv`. These estimates assume a near-frontal view and known wingspan for the predicted class. The control does not assume a runway centerline or infer speed.

#### Two repeats per maneuver, 2048-pixel source

All eight [single-eye captures](metrics/control_capture_811.csv) sustained the 30 Hz cap. The Windows replay used the same frozen models, angular gates and retention policy on every clip. The two passes on each maneuver replay the same synthetic flight. Adjacent frames are correlated.

| Output | Correct | Wrong | Missed | Abstained | Frame age p95 across clips | Replay compute p95 across clips |
|---|---:|---:|---:|---:|---:|---:|
| 1280 × 720 | 1350 | 0 | 134 | 676 | 39.0–39.4 ms | 11.09–12.28 ms |
| 1920 × 1080 | 1591 | 0 | 77 | 492 | 40.9–41.4 ms | 17.26–17.95 ms |

The [matched exposures](metrics/control_paired_811.csv) show 116 and 85 additional correct answers for the DA42 departure. Its paired p95 ray error improved on both takes. On the DA62 landing Full HD gained 45 correct answers on one take and lost five on the other. Ray error worsened on both takes. Repeating 720p alone changed the DA42 count by 92 and the DA62 count by 40. These two maneuvers cannot establish a general gain.

On [jointly available, correctly typed views](metrics/control_pose_811.csv), median absolute range error fell from 5.4–5.7% to about 2.4% on the DA42 and from 2.5–2.9% to 2.0–2.1% on the DA62. Only 116 of 540 frames qualified on the first departure. This comparison excludes the difficult frames where either estimate was unavailable.

### Sampling limits of the detail camera

Run `python -m airwatch.detail_budget` to reproduce these geometric bounds. The measured cameras use centered 16∶9 rectilinear gates. Unreal adds one degree of horizontal field of view to each square source texture for interpolation. The horizontal sample count inside the gate is the texture width multiplied by `tan(FOV/2) / tan((FOV + 1°)/2)`. This is an upper bound on source detail before filtering, rain, optical blur and video encoding.

| Sensor width | Source width | 8° departure samples | 6.5° landing samples | Coverage |
|---:|---:|---:|---:|---|
| 1280 | 2048 | 1820 | 1774 | Both exceed output |
| 1920 | 2048 | 1820 | 1774 | Current Full HD output is slightly undersampled |
| 1920 | 2240 | 1990 | 1941 | Both exceed output |
| 3840 | 4096 | 3639 | 3549 | Both undersampled |
| 3840 | 4480 | 3981 | 3881 | Proposed UHD control |

The UHD rows are projections. At 4480 the two color and depth textures alone require 612.5 MiB. At 3840 a six-view half-float atlas requires 675 MiB, even with five idle cameras. A single square view requires 112.5 MiB in the same format. Transferring one square BGRA8 view at 30 Hz would copy 1687.5 MiB/s before conversion or encoding. These calculations exclude auxiliary targets, staging buffers and shared memory. They cannot predict frame rate. Benchmark a single eye first and keep the six-camera path separate.

After the regular eight control captures, repeat their order with a 1120-pixel cube face. Dense static and aircraft textures then span 2240 pixels each. The cube changes along with both textures, and this second block runs later. Account for both effects when interpreting differences.

```powershell
python -m airwatch.capture_control --first 2 --cube 1120 --capture --score CaptureSource811
python -m airwatch.source_delta SourceDelta811 CaptureControl811 CaptureSource811
```

The second command pairs equal sensor sizes, actors, take numbers and times. It checks model hashes, the video and metadata hashes recorded at scoring, sensor response, camera calibration, recorded sampling width and timing. Each trial has a separate output directory. Only offline scoring reads the reference poses.

#### Does more source detail help?

The [source comparison](metrics/source_delta_paired_811.csv) holds each output format fixed. The 2240-pixel source still delivered 30 fps on this single-camera trial. At Full HD the two DA42 departures lost 42 and 76 correct answers compared with the 2048 source. The DA62 landings lost five and gained eight. No wrong primary answers appeared. [Pose errors](metrics/source_delta_pose_811.csv) use only matched correct estimates.

Within the [2240 block](metrics/source_2240_paired_811.csv), 720p scored 1,382 correct, 122 missed and 656 abstained. Full HD scored 1,476 correct, 79 missed and 605 abstained. The DA42 p95 angular error improved on both takes, while the DA62 error increased on both. The repeated 720p departure alone changed by 161 correct frames, larger than the aggregate gain of 94 frames. More source samples did not reliably improve identification. Keep both original control blocks when testing UHD.

#### UHD capture and throughput

Run `python -m airwatch.uhd_trial --first 2 --repeat` to print the four proposed pairings without starting Unreal. This requires a renderer supporting `-OpticsSingleUHD` for actual capture. The reader accepts a separate `KDABFR02` header only for a single 3840 × 3840 camera-zero buffer. Its centered 16∶9 aperture is 3840 × 2160. The two shared pixel slots together use 112.5 MiB. Existing `KDABFR01` streams keep the six-cell layout, and the reader rejects a UHD six-cell atlas.

The experiment requires a completed Full HD control with cube width 1120. The expected UHD aircraft source width is 4480. Each trial checks projection, sensor response, matched scene times and the absence of lost exposures. The 30 fps wall cap is the first choice. Separate 15 and 10 fps capture limits are available to study matched imagery if the pipeline cannot hold 30 fps. The simulator still advances by one thirtieth of a second per frame. A slowed capture played back at 30 fps cannot establish real-time performance.

After rebuilding the renderer, use the following for the first departure only.

```powershell
python -m airwatch.uhd_trial --first 2 --actor DA42 --capture
python -m airwatch.uhd_trial --first 2 --actor DA42 --score UHDDeparture811
```

Scoring reruns the 720p and Full HD controls at the same 1120 cube setting alongside UHD with identical model weights. It saves all three pairwise comparisons, per-exposure decisions, source digests, pose availability and processing times. Keep the same `--cap`, `--actor` and `--repeat` options between capture and scoring. The wall cap is recorded in the UHD recording name. Failed or incomplete takes are preserved and rejected on reuse.

The initial DA42 take requested 30 fps. Unreal rendered 27.68 ticks/s and reported zero GPU skips. The reader delivered 10.32 frames/s. The ten-slot encoding queue filled, the longest enqueue took 824 ms, and the saved video held 342 slots. This recording failed the clock check and is excluded from identification and pose scores. These measurements include concurrent laptop workloads. They do not isolate the GPU's maximum rate.

The same DA42 take at `--cap 10` delivered 9.9995 frames/s, 540 distinct exposures and a closing timestamp. The queue peaked at one. The p95 frame age was 119.6 ms and the scene ran at one third real time. Each frame contains a native 3840 × 2160 gate with a credit strip underneath. The recognition reader crops the strip.

The first DA62 landing at the same cap delivered 3.59 frames/s under load. It missed 330 of 540 intended exposures and timed out during shutdown. The renderer subsequently exited. Exclude it from scoring. The two 10 fps attempts demonstrate why the cap alone is insufficient. Use only the successful departure for the initial comparison.

```powershell
python -m airwatch.uhd_trial --first 2 --cap 10 --actor DA42 --capture
python -m airwatch.uhd_trial --first 2 --cap 10 --actor DA42 --score UHDDeparture811
```

#### Native resolution on one blue DA42 departure

The [three-size comparison](metrics/uhd_departure_paired_811.csv) uses 540 exposures from one heavy-rain maneuver. All three views share scene times and calibration. [Reader and replay timings](metrics/uhd_departure_capture_811.csv) came from separate passes. The replay ran under heavy contention and excludes video decoding. The same 720p and Full HD recordings previously scored in 12.78 and 16.95 ms p95, with identical decisions. There is no low-load UHD timing yet.

| Sensor | Correct | Wrong | Missed | Abstained | p95 compute under load | p95 ray error on 261 common frames |
|---|---:|---:|---:|---:|---:|---:|
| 720p | 95 | 0 | 74 | 371 | 38.97 ms | 0.03737° |
| Full HD | 205 | 0 | 39 | 296 | 52.49 ms | 0.02921° |
| UHD | 123 | 0 | 252 | 165 | 98.92 ms | 0.02229° |

UHD improved angular precision where all three found the aircraft, but missed 252 frames. Full HD yielded the most correct answers. On the [77 common correct metric estimates](metrics/uhd_departure_common_811.csv) median absolute range error was 7.94%, 1.27% and 4.89% respectively. The [pairwise pose comparisons](metrics/uhd_departure_pose_811.csv) have different denominators. One aircraft in a single maneuver cannot establish a preferred resolution for other types or weather.

Run `python -m airwatch.uhd_replay UHDScale811 UHDDeparture811` to compare four search modes on that saved UHD recording. Native uses a full-size motion history. Half uses 1920 × 1080 for detection and outlines. Normalize uses 1280 × 720. Reference ranks a reduced residual and samples the networks at native resolution. All report points in the original camera coordinates. The comparison fixes the model and recording hashes, limits decoding to one FFmpeg thread and requires that native decisions match the original replay. The live `--half-detail` option accepts one UHD aperture only.

The [four searches](metrics/uhd_scales_811.csv) all used the same 540 stored UHD images. The p95 angles below use only the 286 frames localized in all four runs. Compute includes the resize, search and tracking. It excludes the decoder, recording and renderer.

| Search | Correct | Wrong | Missed | Abstained | Common ray error p95 | Compute p95 | Over 33.3 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| Native | 123 | 0 | 252 | 165 | 0.0221° | 55.61 ms | 529 |
| Half | 341 | 0 | 17 | 182 | 0.0265° | 35.36 ms | 60 |
| Normalize | 368 | 0 | 20 | 152 | 0.0316° | 28.87 ms | 5 |
| Reference | 346 | 0 | 19 | 175 | 0.0332° | 60.47 ms | 534 |

On this departure, [normalizing the detector input](metrics/uhd_scale_pairs_811.csv) gained 261 correct answers and lost 16 compared with native. Half improved median absolute range error from 4.15% to 2.19% on the [111 common metric estimates](metrics/uhd_scale_pose_811.csv). The one recorded departure cannot establish performance on landings, other colors or other aircraft. All modes used the same 10 fps recording with a 30 Hz scene clock. Even a fast offline replay cannot establish real-time capture.

#### Native crops for bearing estimation

Run `python -m airwatch.uhd_replay UHDAnchor811 UHDScale811 --anchors` after the four-scale replay. The experiment verifies the sensor and model hashes and reproduces the saved normalized decisions and errors. It uses one OpenCV decoder thread and the same CPU detector. It rejects differences in primary localization availability, type selection, confidence or counts of additional tracks across the three arms.

The baseline searches a 1280-wide image. The control makes two additional detector measurements from that same image per active track. The detail arm takes the same two windows from the original UHD pixels, converts the small samples to luminance and reuses the normalized motion residual with pixel-center alignment. No additional history of UHD frames is needed. Each arm processes up to four tracks in one extra detector batch per exposure. Both votes must support the tracked box and agree on its anchor. A rejected update leaves the original anchor in place.

Only the anchor used to calculate a bearing can change. Center, scale, assignment and silhouette evidence stay fixed. This isolates the effect of native sampling from repeating a measurement. The count of accepted refinements includes secondary tracks. Report p95 over all matching localized frames separately from the smaller four-scale intersection. Compute times exclude decode, capture and transport.

On the [blue DA42 departure](metrics/uhd_anchor_811.csv), each arm found the same 520 of 540 primary exposures. Each gave 368 correct classifications, zero incorrect and 152 abstentions. Angular error fell on 402 of 520 exposures for native sampling compared to the baseline, and on 319 compared to the control.

| Anchor measurement | Median angular error | p95 angular error | Processing p95 | Frames over 33.33 ms |
|---|---:|---:|---:|---:|
| Normalized baseline | 0.01100° | 0.02812° | 376.38 ms | 532 / 540 |
| Extra normalized crops | 0.00936° | 0.02050° | 121.69 ms | 537 / 540 |
| Extra native crops | 0.00900° | 0.01997° | 310.61 ms | 529 / 540 |

The extra normalized measurements accounted for most of the p95 improvement. Native sampling reduced p95 by a further 0.00053°. [Median height error](metrics/uhd_anchor_pose_811.csv) increased from 0.776 m to 0.835 m among 368 conditional estimates. Median range error remained 4.65%. This single departure does not establish a general improvement in 3D accuracy.

These serial runs had below-normal Windows process priority and overlapped training and other evaluations. Even the unchanged baseline took 76.0 ms at the median, compared to 21.76 ms in the earlier scale test. No speed ranking or real-time claim follows from these timings. Repeat under controlled load before selecting a deployment mode.

#### Native crops for silhouette classification

Run `python -m airwatch.uhd_replay UHDOutline811 UHDScale811 --outlines` to isolate how the luminance image reaches the two silhouette networks. This is a separate experiment from anchor refinement. The 1280-wide search, temporal residual, bounding boxes and anchor estimates remain fixed. The evaluator checks the baseline against the verified scale replay and rejects any change in detection availability, angular error, anchor error, recovery status or number of extra tracks.

The control uses the 1280-wide luminance image for each 96 × 56 window. The point variant samples that window directly from the UHD color image, then converts it to grayscale. The grid variant averages four evenly spaced samples per output pixel before conversion. All three use the same extent centered on the same aircraft detection. The type heads continue to see binary silhouettes only. Read `normalize_pairs.csv` for gains, losses and type changes at identical frame indices. Counts are correlated within the same simulated pass.

The [UHD silhouette replay](metrics/uhd_outline_811.csv) localized the same 520 of 540 frames in each arm. All three had zero incorrect primary classifications and a matched p95 bearing error of 0.02812°. The normalized baseline issued 368 correct labels with 152 abstentions. Single-point native sampling fell to 349 correct with 171 abstentions. The four-sample grid rose to 404 with 116 abstentions. All 36 [additional correct frames](metrics/uhd_outline_pairs_811.csv) came from earlier abstentions, with no previously correct frames lost.

This is a promising result on one blue DA42 departure. No arm had an incorrect leading candidate on localized exposures. Additional maneuver, paint and type trials are necessary to check discrimination. P95 processing spanned 64.41 to 347.50 ms under varying concurrent load. Use these timings to document missed deadlines only. They do not isolate the processing cost of grid sampling.

#### Three-to-one detail search

The normalized 3840 × 2160 detector path can take the central pixel of each 3 × 3 cell directly. With the existing resize convention the source coordinate of output pixel `x` is `(x + 0.5) × 3 − 0.5 = 3x + 1`. The exact nearest-neighbor kernel samples the same location as bilinear interpolation for this integer ratio. The half-size and Full HD paths keep linear interpolation. This shortcut preserves the original aliasing behavior.

Use `python -m airwatch.uhd_decimation UHDDecimate811 UHDScale811` for an isolated CPU comparison. Both resize kernels run on each decoded BGR aperture in alternating order on one OpenCV thread. After four warmups, every output must match pixel for pixel. The test records elapsed and calling-thread CPU durations separately. Decode, equality checks and hashing are outside the timed sections. The resulting hash covers all normalized images in frame order.

The [paired Windows test](metrics/uhd_decimation_811.csv) confirmed pixel equality on all 540 frames. Direct sampling finished sooner on 521 frames. Median elapsed resize time fell from 14.98 to 6.52 ms, with a median paired saving of 7.94 ms. The median saving was 8.15 ms with linear first and 7.76 ms in the reverse order. The thread clock had many zero or 15.625 ms readings, making individual thread-time percentiles unreliable. The laptop was on battery with concurrent jobs. This comparison covers the resize operation alone. The camera still renders and transfers its full aperture.

#### Joint UHD replay

After the isolated anchor and outline comparisons, run `python -m airwatch.uhd_joint UHDJoint811`. Each frame is decoded once. Two analyzers keep independent tracking histories and take turns running first. The baseline uses normalized detection and outlines. The joint arm also measures native anchors and uses four-sample grid crops for luminance in the outline stage. The script verifies the recording and weight hashes. It checks each matched bearing against the anchor-only experiment, and each published primary type against the outline-only experiment. Reference poses enter after inference.

| Blue DA42 departure | Correct | Wrong | Missed | Withheld | p95 angular error | Compute p50 / p95 | Above 33.33 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| Normalized | 368 | 0 | 20 | 152 | 0.02812° | 28.13 / 37.10 ms | 113 / 540 |
| Joint | 404 | 0 | 20 | 116 | 0.01997° | 30.50 / 40.04 ms | 174 / 540 |

The [matched joint results](metrics/uhd_joint_811.csv) preserve the 36 additional correct answers and reduce angular p95 by about 29% over the normalized baseline. The [order breakdown](metrics/uhd_joint_timing_811.csv) shows that the joint arm costs more at the median in either processing order. These are Windows CPU measurements under concurrent load. The single-thread decoder alone exceeded 33.33 ms on 538 frames. Adding each arm's processing time to that frame's shared decode time exceeded the budget on all frames in both arms. Neither calculation includes Unreal rendering, camera transfer, display or waiting for reports. This is one recorded pass at a 10 fps wall cap with 30 Hz scene ticks.

To reproduce the joint visual path on the original UHD recording with local experimental weights, use the following PowerShell command from the project root. Keep the full capture folder and calibration intact.

```powershell
$r = 'Results/Recognition/weather'
$clip = 'Results/Overnight/CoatStep2E3840_DA42_departure_blue_C1120_Cap10/00_DA42_departure'
python -m airwatch.run --recording $clip --backend cpu --normalize --sweep rank --reference-gates --weights "$r/Robust811/detail.onnx" --segment "$r/Edge811/mask.onnx" --outline "$r/TrafficMix811/outline.onnx" --pair "$r/Standard811/mask.onnx" "$r/Standard811/outline.onnx" --crop-mode polarity --history 6 --recheck --clutter-check --startup-margin --retain --anchor-mode native --outline-sampling grid --output joint.jsonl
```

Set `$clip` to the folder containing the original video and sensor metadata. The ordinary reader has its own decode and threading settings. Use the paired benchmark for timing comparisons. Neither native option is enabled by default.

#### Checking the same settings across Full HD paint trials

The UHD study covers one departure. To check whether its two native crop settings help other finishes and maneuvers, replay both Diamond models through departures and landings using all five existing Full HD finishes. Each arm uses a 1280-wide search on the same 1920 × 1080 recordings. Keep the history and acceptance policy fixed. The first pass uses reduced pixels for both tasks. The second pass takes the bearing and silhouette crops from the original sensor.

```powershell
$r = 'Results/Recognition/weather'
$shared = @('--stepped','--hz','30','--skew-ms','2','--edge','1920','--reference-gates','--normalize',
            '--weights',"$r/Robust811/detail.onnx",'--segment',"$r/Edge811/mask.onnx",
            '--outline',"$r/TrafficMix811/outline.onnx",'--pair',"$r/Standard811/mask.onnx",
            "$r/Standard811/outline.onnx",'--backend','cpu','--sweep','rank','--crop-mode','polarity',
            '--history','6','--recheck','--clutter-check','--startup-margin','--retain','--save')
python -m airwatch.material_cadence TransferNormalize811 @shared
python -m airwatch.material_cadence TransferJoint811 @shared --anchor-mode native --outline-sampling grid
python -m airwatch.sensor_transfer TransferAudit811 TransferNormalize811 TransferJoint811
```

The audit checks calibration, clocks, timing counts, saved decisions, model settings and every track box. Both arms must locate the same primary tracks. Their anchor points and accepted labels may differ. Read `summary.csv` for pooled errors and decisions, `groups.csv` for simultaneous agreement across all five finishes and `clips.csv` for individual failures. The two stock renders provide a repeatability check. Other tracks are counted separately. Their labels are not scored against fleet truth by this audit.

Across [10,548 shared primary matches](metrics/transfer_summary_811.csv), joint native crops reduced bearing error p95 from 0.025774° to 0.016803°. The change improved 7,188 measurements and worsened 3,360. All [four maneuvers](metrics/transfer_groups_811.csv) improved at p95. On 10,800 primary exposures the joint method gained 155 correct decisions and lost 49, reaching 8,944 correct, 60 wrong, 252 missed and 1,544 withheld. Simultaneous successes on all five finishes rose from 1,036 to 1,127 of 2,160 ticks. All [primary errors](metrics/transfer_clips_811.csv) occurred on the white DA62 departure, which went from 54 to 60 incorrect DA42 labels. Both replays ran during training, so timing differences cannot be attributed to the crop settings.

Both [normalized](metrics/transfer_fleet_normalize_811.csv) and [joint](metrics/transfer_fleet_joint_811.csv) runs localized only 350 of 8,310 geometrically projected secondary aircraft. Correct secondary decisions fell from 191 to 189, with no wrong secondary labels. Both runs also produced two labels without an association.

#### When to release a type estimate

An optional final filter can withhold an early type and the pose derived from it while keeping the track and bearing. In `airwatch.run`, add `--release-policy recent` to a single-camera silhouette replay using `--startup-margin --pair MASK HEAD --history 6`. Tracker and retention state are unchanged. The default remains off.

The three ramps start with a required 0.50 gap between the leading two class probabilities. The gap decreases linearly toward 0.18 for 2, 2.5 or 3 seconds, then the filter stops intervening. The recent policy uses the three-second ramp but permits an already accepted label when new evidence still supports it. It estimates the last 0.4–0.55 seconds of votes by subtracting earlier cumulative scores, requiring at least four new observations and a recent lead of 0.18. This estimate assumes one vote per reported candidate during warmup. A gap longer than 0.45 seconds resets the filter for that ID.

```powershell
python -m airwatch.release_study ReleaseNormalize811 TransferNormalize811
python -m airwatch.release_study ReleaseJoint811 TransferJoint811
python -m airwatch.release_study ReleaseNative811 SustainHD811 SustainLand811
```

| Full HD configuration | Primary correct, baseline → recent | Wrong, baseline → recent | Recent withheld | Missed | Longest added wait for five consecutive correct calls |
|---|---:|---:|---:|---:|---:|
| [Normalized](metrics/release_normalize_summary_811.csv) | 8,838 → 8,798 | 54 → 6 | 1,744 | 252 | 167 ms |
| [Normalized with native crops](metrics/release_joint_summary_811.csv) | 8,944 → 8,905 | 60 → 10 | 1,633 | 252 | 133 ms |
| [Native with sustained margins](metrics/release_native_summary_811.csv) | 9,258 → 9,252 | 0 → 0 | 1,357 | 191 | 33 ms |

Each row reuses the same 20 development recordings. Compare policies within a row. The native row also uses sustained margins. The strict three-second ramp removed all primary mistakes in both normalized runs but withheld 124 and 119 previously correct decisions respectively. Neither filter improves the native result. The candidate policies were informed by these recordings and still need independent validation.

The first 140 frames of the white DA62 departure also ran through the normal CLI with the recent filter. Its 205 observations matched the offline visual decisions, including 49 withheld outputs with type-dependent position and attitude cleared. See the per-clip timing and paint comparisons for [normalized timing](metrics/release_normalize_clips_811.csv), [normalized paint](metrics/release_normalize_paint_811.csv), [joint timing](metrics/release_joint_clips_811.csv), [joint paint](metrics/release_joint_paint_811.csv), [native timing](metrics/release_native_clips_811.csv) and [native paint](metrics/release_native_paint_811.csv).

#### Background traffic in the Full HD rain trials

Run `python -m airwatch.paint_fleet FleetWidths811 SustainHD811 SustainLand811` for a downstream fleet audit of the native Full HD sustained-margin runs. The same command accepts a single combined 20-clip recording analysis. It assigns each observation to at most one fully projected aircraft within one quarter of its reference width, then separates duplicate tracks, partial views and unexplained observations. Each frame and aircraft can contribute one hit. These geometric projections do not measure occlusion, contrast or the number of usable images.

| Geometric reference | Projected | Missed | Withheld | Correct | Wrong |
|---|---:|---:|---:|---:|---:|
| Primary Diamond | 10,800 | 191 | 1,351 | 9,258 | 0 |
| Other aircraft under 30 px | 1,265 | 1,265 | 0 | 0 | 0 |
| Other aircraft at least 150 px | 7,045 | 6,316 | 229 | 500 | 0 |

The [full counts](metrics/fleet_summary_811.csv) expose a major coverage gap. Only 729 of 8,310 secondary projections had a matching observation. The [width bands](metrics/fleet_widths_811.csv) show that many missed secondary aircraft were already large in the frame. No secondary widths fell between 30 and 150 pixels. The [per-model results](metrics/fleet_models_811.csv) include 269 correct secondary C172P and 231 correct secondary DA42 decisions. All 1,590 secondary DA62 projections were missed. Both Diamonds receive the body material change on edited passes, so their paint changes are correlated.

Among 1,346 unexplained observations there was [one accepted label](metrics/fleet_review_811.csv). On frame 304 of the blue DA62 departure the DA62 track center was 0.275 reference widths from the projected center, outside the 0.25 matching threshold. The track had matched on frame 303. The label remains unexplained in this count. The 32 partial-view observations received no labels. Visual and final labels agreed on all 12,716 observations.

#### Slow motion in the background

Visual inspection of the stock clips showed two different failure cases. The DA42 behind the departing DA62 moved behind a building near the end of the shot. Other misses included clearly visible aircraft such as the C172P behind the departing DA42. The secondary targets in these four examples moved roughly 0.26–0.49 pixels per frame at 30 Hz.

Run `python -m airwatch.peak_review PeakReview811` on the four stock Full HD recordings. The [proposal study](metrics/peak_review_811.csv) samples frame 36 and every tenth frame thereafter. It checks for a motion peak within one quarter of an aircraft width and independently checks for a first-pass detector box within that distance with foreground probability above 0.65. All model inputs are computed before projecting references. The probe stops before clustering, subsequent detection, tracking or classification.

| Motion history at 30 Hz | Primary boxes / 204 | Secondary peaks / 128 | Secondary boxes / 128 |
|---|---:|---:|---:|
| 6 and 17 frames throughout | 200 | 113 | 26 |
| 18 and 36 frames for peak selection only | 200 | 114 | 24 |
| 18 and 36 frames for peaks and detector inputs | 200 | 114 | 69 |

Longer motion history changed the detector response much more than the number of nearby peaks. The secondary C172P behind the departing DA42 accounts for 29 of the 43 additional hits. The secondary DA62 behind the landing DA42 still had only three hits in 23 sampled projections. These are repeated views from a small synthetic development set.

The opt-in `--sweep slow` applies the longer residual to both detector stages and silhouette processing. It starts with ordinary rank sampling, then compares against frames nearest 0.6 and 1.2 seconds in the past when the bounded history spans 1.2 seconds. High input rates that cannot fit that interval in 48 frames retain short sampling. To test the full pipeline, repeat the native sustained-margin paint replay with this sweep, save all 20 clips together as `SlowHD811` and run `python -m airwatch.paint_fleet FleetSlow811 SlowHD811`. A strong first-pass box alone does not establish a correct label.

The [full long-history replay](metrics/fleet_slow_summary_811.csv) localized 3,283 of 8,310 secondary projections, up from 729 with ordinary rank sampling. It produced 2,950 correct secondary labels, up from 500. Primary correct calls fell by 417 to 8,841 of 10,800. The system missed 184 primary projections and withheld 1,775 labels. No assigned primary or secondary label was wrong. However, 740 additional calls were associated with partial views and 17 calls were unexplained. These do not count as correct identifications.

The [per-aircraft data](metrics/fleet_slow_models_811.csv) show that 2,409 of those secondary correct calls were C172P, 526 were DA42 and just 15 were DA62. The [width breakdown](metrics/fleet_slow_widths_811.csv) uses the same geometric denominator as the earlier test. Keep long history experimental while investigating the primary losses and partial views.

The [paired comparison](metrics/slow_delta_summary_811.csv) finds 400 newly correct primary calls and 817 lost. All 817 losses were withheld types on localized aircraft. On 10,609 shared primary localizations the 95th percentile angular error rose from 0.023192° to 0.030204°. The [paint comparison](metrics/slow_delta_paint_811.csv) finds 1,128 timestamps correct across all five recordings of a trajectory, down from 1,372. The largest primary loss was the DA62 landing at 326 fewer correct calls. Secondary targets gained 2,450 correct calls and lost none, although 5,019 projected secondary instances went unlocalized in both methods. See the [clip transitions](metrics/slow_delta_clips_811.csv) and [unassigned calls](metrics/slow_delta_unmatched_811.csv).

#### Withholding labels at the sensor boundary

The optional single-camera `--frame-margin 0.1` requires space on both sides of the predicted box equal to 10% of its width, with the equivalent check vertically against its height. The check runs after track processing and leaves the bearing and diagnostic candidate available. It suppresses the reported type, pose and scale-dependent measurements. It uses only sensor dimensions and image detections. A zero margin still requires the entire predicted box inside the frame. Omitting the flag disables the check.

```powershell
python -m airwatch.frame_study FrameSlow811 SlowHD811
python -m airwatch.frame_study FrameSustain811 SustainHD811 SustainLand811
```

| Margin | Correct primary | Correct secondary | Calls on partial views | Unexplained calls |
|---|---:|---:|---:|---:|
| Off | 8,841 | 2,950 | 740 | 17 |
| 0 | 8,841 | 2,950 | 385 | 17 |
| 0.10 | 8,841 | 2,949 | 22 | 17 |
| 0.25 | 8,841 | 2,941 | 1 | 17 |

These are [long-history development results](metrics/frame_slow_summary_811.csv) with [per-clip counts](metrics/frame_slow_clips_811.csv). The [ordinary sustained replay](metrics/frame_sustain_summary_811.csv) retained all 9,258 correct primary and 500 correct secondary calls at every margin, with [one unexplained call](metrics/frame_sustain_clips_811.csv). An undersized detection can pass this check. For example, in frames 153, 157 and 159 of the blue DA42 landing a DA62 detection spanned roughly 92–104 pixels against a 236-pixel projected span. The estimated center missed the association gate. Withholding labels near a boundary left these unexplained calls intact. Keep the option experimental.

An independent CLI run with `--sweep slow --frame-margin 0.1 --limit 360` on the stock DA42 landing matched the offline filter on all 514 observations for track ID, type, retention flags and availability of metric, attitude and size-based range. It suppressed 75 labels.

#### Checking conditional altitude at KDAB

The 17 unexplained DA62 labels in the long-history replay came from three separate tracks. The blue and repeat clips had estimates near the background aircraft. The two red calls were near x = 1,175 and 1,168 pixels, far from the other two clusters. Their common issue was geometric. All 17 positions from apparent wingspan placed the aircraft roughly 14.5 to 20.2 m below mean sea level.

The opt-in `--min-msl-m 0` vetoes a published type, attitude and position when the estimated MSL altitude falls below zero. The KDAB runway endpoints in `sitegeo.py` are roughly 8.6–10.0 m above MSL. The extra tolerance allows some camera and span error. This bound uses the calibrated optical ray, conditional range and local geoid offset. The camera still reports a bearing and an unconfirmed candidate. An observation without a position is unchanged. The check precedes the sensor margin and feed comparison, and never changes tracker state. A different site, datum or view requires independent validation. An implausible range can accompany a correct class, particularly with an oblique or obscured wing.

```powershell
python -m airwatch.floor_study FloorSlow811 --paint SlowHD811
python -m airwatch.floor_study FloorSustain811 --paint SustainHD811 SustainLand811 --weather SustainWeather811
```

| Long history | Correct primary | Correct secondary | Partial calls | Unexplained |
|---|---:|---:|---:|---:|
| Original | 8,841 | 2,950 | 740 | 17 |
| Sea level only | 8,841 | 2,949 | 740 | 0 |
| Sea level and 10% margin | 8,841 | 2,948 | 22 | 0 |
| Sea level and 25% margin | 8,841 | 2,940 | 1 | 0 |

The [development sweep](metrics/floor_slow_summary_811.csv) used the same data that motivated the floor. The [individual clips](metrics/floor_slow_clips_811.csv) show a lost correct DA42 call in the stock DA62 departure. Frame 425 had an estimated height of −7.49 m MSL. An independent CLI replay with both the zero metre bound and 10% margin on the first 180 frames of the blue DA42 landing reproduced the offline publication decisions for all 187 observations, including the three floor vetoes.

On [ordinary sustained replay](metrics/floor_sustain_summary_811.csv) the floor left all call counts unchanged, including one unexplained paint call and four incorrect secondary calls in heavy rain. Both sensor margins removed the five partial-view labels in the mixed weather set. See the [clip breakdown](metrics/floor_sustain_clips_811.csv). These controls leave most missed background aircraft unresolved.

#### Sparse silhouettes in heavy rain

All four incorrect secondary calls in the sustained heavy-rain replay came from track 28 during the B739 landing. Visual inspection showed a low-contrast aircraft behind the arriving jet. The detection spanned 94–102 pixels against a projected A320neo width of about 187 pixels. The four DA62 calls were direct detections. Their estimated heights were plausible at 14–16 m MSL. Each had very few usable silhouettes in the previous second.

| Frame | Usable outlines / track observations | DA62 score |
|---|---:|---:|
| 511 | 3 / 30 | 0.49 |
| 519 | 6 / 29 | 0.44 |
| 520 | 7 / 29 | 0.45 |
| 521 | 8 / 30 | 0.44 |

The experimental single-camera `--outline-coverage 0.5` requires at least half of the track observations in the trailing second to yield a silhouette candidate. Both direct and recovered observations count. Missing detections contribute to neither count. The current exposure is included and a gap over 450 ms starts a new window. This checks whether the classifier received usable inputs. It does not require agreement on a particular class. Failed checks preserve bearing and diagnostic candidate while withholding type, attitude and metric position. The filter never changes tracker history.

```powershell
python -m airwatch.coverage_study Coverage811 --paint SustainHD811 SustainLand811 --weather SustainWeather811 Pair811ControlWeather Pair811ContourWeather MotionWeather811
python -m airwatch.coverage_study CoverageSlow811 --paint SlowHD811
```

| Heavy rain | Primary correct before and after | Secondary correct before and after | Secondary wrong before | Secondary wrong at 50% |
|---|---:|---:|---:|---:|
| Sustained | 4,980 | 51 | 4 | 0 |
| Paired control | 4,908 | 237 | 2 | 0 |
| Paired contour | 4,928 | 240 | 3 | 0 |
| Motion normalization | 4,976 | 50 | 4 | 0 |

The [coverage sweep](metrics/coverage_summary_811.csv) shows that 25% left one error per model and 40%, 50% and 75% withheld every wrong secondary label. The [clip breakdown](metrics/coverage_clips_811.csv) places all these errors in the same synthetic encounter. This is one development failure case across four models. The sustained model still withheld 428 of 479 localized secondary observations at 50%. It missed 91 of 5,347 primary projections and withheld 276 primary labels. Neither the ordinary nor [long-history paint replay](metrics/coverage_slow_summary_811.csv) lost correct calls. The [long-history clips](metrics/coverage_slow_clips_811.csv) retained the same partial and unexplained calls. Use separate geometry checks for those cases.

An independent CLI run of the B739 heavy-rain landing with the sustained settings and `--outline-coverage 0.5` matched the offline screen on 698 observations across 532 distinct exposure times. Four wrong DA62 labels became abstentions. No corrected A320neo labels were produced.

#### How many other aircraft were in frame?

Run `python -m airwatch.weather_fleet FleetWeather811 SustainWeather811 Pair811ControlWeather Pair811ContourWeather MotionWeather811` after scoring and auditing each development replay. This comparison uses the original model decisions before the optional coverage or geometry filters. All methods share the same motion detector here.

The evaluator reconstructs the fleet once per recording, checks that every replay has the expected increasing sequence of exposure times and assigns detections one-to-one. The denominator includes each fully projected aircraft on each distinct exposure, even if every replay missed it. Projection alone cannot establish whether trees, buildings or nearer aircraft hide part of a silhouette. Each angle compares the optical bearing with the direction from the surveyed camera position in the simulation to the aircraft reference point. Paired percentiles use the same localized exposures in every run. Observations with withheld labels contribute bearing errors.

| Sustained replay | Projected | Localized | Correct | Wrong | Withheld | Paired angular p95 |
|---|---:|---:|---:|---:|---:|---:|
| Heavy rain primary, 1280 × 720 | 5,347 | 5,256 | 4,980 | 0 | 276 | 0.03297° |
| Heavy rain secondary, 1280 × 720 | 2,216 | 479 | 51 | 4 | 424 | 0.05396° |
| M6 secondary, 1280 × 720 | 1,544 | 564 | 348 | 0 | 216 | 0.02122° |
| M4 secondary, 944 × 531 detail cell | 1,327 | 162 | 114 | 0 | 48 | 0.10307° |

The [pooled results](metrics/weather_fleet_group_811.csv) separate limited detection from type uncertainty. In heavy rain the detector missed 1,737 of 2,216 secondary projections. The [aircraft breakdown](metrics/weather_fleet_aircraft_811.csv) shows that only 51 of 530 secondary DA42 projections were localized. DA62 localization was higher at 372 of 849, yet the sustained classifier labeled only one correctly. The contour model reached 190 correct secondary DA62 calls with the same localizations, while primary DA62 correct calls fell from 832 to 801. The [clip results](metrics/weather_fleet_clip_811.csv) trace the entire 189-call secondary gain to the single C172P departure. It needs replication across independent trajectories.

The [original timing records](metrics/weather_fleet_timing_811.csv) include unassigned calls, track identity changes and inference times. In the sustained heavy rain run no inference step exceeded 33.3 ms and the slowest clip p95 was 17.19 ms. These figures exclude rendering, transfer and decoding. Other runs had different training contention, so the times do not establish a model speed ranking.

#### Separating motion detection from silhouette classification

The `--sweep slow_search` experiment uses the same long motion history as `slow` for detection and track recovery, then supplies the original short motion signal to the silhouette models. This isolates whether longer history helps to locate slow aircraft while changing the mask used to distinguish the two Diamonds. The two stages share the grayscale frame history. The second motion image is calculated once per frame with active detections.

For a 90-frame CLI replay of the stock DA62 departure, the 160 observations preserved track IDs and detection geometry within 0.0001 pixels of the long-history replay. Type scores changed on 106 observations, all after warmup. This is a wiring check. For the full comparison, replay the same twenty clips using `--sweep slow_search` in place of `--sweep slow`, keeping the native resolution and sustained margins, and use these commands.

```powershell
python -m airwatch.paint_fleet FleetSearch811 SlowSearchHD811
python -m airwatch.sweep_delta SearchDelta811 --change search --base SustainHD811 SustainLand811 --variant SlowSearchHD811
python -m airwatch.sweep_delta OutlineDelta811 --change outline --base SlowHD811 --variant SlowSearchHD811
```

The outline comparison requires an identical digest of all saved frame numbers, times, track IDs, centers, anchors, box sizes, bearing rays and recovery flags. It includes tracks without a fleet association. Classification scores and accepted labels can change.

All twenty clips passed the geometry digest check. Compared with long history throughout, [restoring the short residual for silhouettes](metrics/outline_delta_summary_811.csv) gained 528 correct primary calls and lost 179. The [fleet replay](metrics/fleet_search_summary_811.csv) had 9,190 correct, 184 missed and 1,426 withheld primary calls. Of 8,310 projected secondary exposures, 2,949 were correct, three were wrong, 331 were withheld and 5,027 were missed. See the [model counts](metrics/fleet_search_models_811.csv) and [projected widths](metrics/fleet_search_widths_811.csv).

Compared with [ordinary sustained tracking](metrics/search_delta_summary_811.csv) this cost 68 correct primary calls. Primary angular p95 worsened from 0.023192° to 0.030204° on 10,609 shared detections. The [paint results](metrics/search_delta_paint_811.csv) show 1,190 timestamps correct across all five captures, down from 1,372. The blue DA42 landing contributed only 169 correct primary calls while the stock and repeat versions each had 526. See [clip transitions](metrics/search_delta_clips_811.csv) and [unassigned calls](metrics/search_delta_unmatched_811.csv).

The three secondary errors occurred on track 13 behind the repeated DA62 departure. The system called a DA42 a DA62 on frames 261, 263 and 276. All three were direct detections. With the longer silhouette residual the same track favored DA62 but withheld the label on these frames. Run `python -m airwatch.release_study ReleaseSearch811 SlowSearchHD811` to repeat the [startup policy comparison](metrics/release_search_summary_811.csv). The two-second ramp withheld all three errors at a cost of 23 correct primary and 25 correct secondary calls, with up to 400 ms additional delay. This result comes from one encounter and the sweep remains experimental.

#### Delaying decisions on intermittent tracks

The three wrong secondary calls above came from a track seen just 15 times over frames 239–277. A conventional startup margin decays with elapsed time even if the camera keeps producing frames without a detection. The `observed` policy instead credits the time since the preceding processed frame only when the track is observed, including recovered detections. The first observation gets zero credit. A gap over 450 ms clears its history.

The `half_rate` policy lets the original 1.5-second startup margin relax normally for tracks seen during at least half the elapsed time. Otherwise it uses twice the accumulated observed time. The input frame rate is unchanged. Both policies can only withhold existing labels. The same flags work in `airwatch.run` and `airwatch.score`, which records enabled options in its summary.

```powershell
python -m airwatch.release_study SupportSearch811 SlowSearchHD811
python -m airwatch.floor_study FloorSearch811 --paint SlowSearchHD811
python -m airwatch.coverage_study CombinedSearch811 --combined --paint SlowSearchHD811 --weather SustainWeather811
python -m airwatch.coverage_study CombinedSustain811 --combined --paint SustainHD811 SustainLand811
```

Apply `--outline-coverage 0.5 --frame-margin 0.1 --min-msl-m 0` to the sustained paired silhouette settings for the filters row. Add `--release-policy half_rate` to reproduce the final row.

| Full HD long search with short silhouettes | Correct primary | Correct secondary | Wrong secondary | Partial or unexplained calls |
|---|---:|---:|---:|---:|
| Original | 9,190 | 2,949 | 3 | 253 |
| Filters | 9,190 | 2,949 | 3 | 0 |
| Filters and ramp2 | 9,167 | 2,924 | 0 | 0 |
| Filters and observed | 9,185 | 2,920 | 0 | 0 |
| Filters and half_rate | 9,190 | 2,949 | 0 | 0 |

The [geometry checks](metrics/floorsearch_summary_811.csv) accounted for the 238 partial and 15 unexplained calls. The [timing policy alone](metrics/supportsearch_summary_811.csv) removed three wrong secondary labels without delaying a sustained primary identification. A 320-frame CLI replay of the repeated DA62 departure matched the combined offline decisions and metric availability on all 511 observations. The only three newly withheld labels were the errors on track 13. The [combined results](metrics/combinedsearch_summary_811.csv) still include 184 missed and 1,426 withheld primary instances, and 5,027 missed and 334 withheld secondary instances. No primary recognition was recovered on the weakest blue paint cases. The [ordinary sustained paint control](metrics/combinedsustain_summary_811.csv) retained its one unexplained label. These checks were developed on the same recordings and need independent evaluation.

On the separate B739 landing in heavy rain, the scoring pipeline with all four options matched the offline screen for all 698 observations. It processed 532 exposures with a 24.22 ms median, 35.93 ms p95 and 47 inference steps over 33.3 ms on the Windows CPU under concurrent training and replay. Decoding and rendering are excluded. The difference from earlier timing runs cannot be attributed to the filters without a controlled comparison.

#### Training seed sensitivity in the Diamond passes

Run `python -m airwatch.seed_votes SeedStart812 --seeds 811 812` after both paired training runs finish all twenty Full HD paint replays. This offline comparison checks the training schedule, distinct initialization and batch streams, exported mask hashes, frozen network hashes and identical tracking geometry. Only the primary foreground mask changes across the independently trained seeds. The detector, secondary mask and outline classifiers are shared. Voting uses only the labels and leaders available at each exposure. Reference associations and paint names enter the evaluation afterward.

Each arm had 10,800 primary projections and missed 191. The last column counts timestamps where all five finishes were correct out of 2,160. The table uses the original startup rules before any additional release filter.

| Mask training | Decision rule | Correct | Wrong | Withheld | All five correct |
|---|---|---:|---:|---:|---:|
| Control | Seed 811 | 9,436 | 0 | 1,173 | 1,532 |
| Control | Seed 812 | 8,797 | 90 | 1,722 | 1,209 |
| Control | Both publish the same type | 8,690 | 0 | 1,919 | 1,197 |
| Control | Strict for 3 s | 9,437 | 0 | 1,172 | 1,527 |
| Contour consistency | Seed 811 | 9,408 | 0 | 1,201 | 1,424 |
| Contour consistency | Seed 812 | 8,615 | 61 | 1,933 | 1,136 |
| Contour consistency | Both publish the same type | 8,586 | 0 | 2,023 | 1,120 |
| Contour consistency | Strict for 3 s | 9,286 | 0 | 1,323 | 1,402 |

The [error records](metrics/seed_start_errors_812.csv) locate every wrong primary call in a DA62 departure labeled DA42. Seed 812 made 15 stock and 75 white errors with control training. With contour consistency it made 37 white and 24 red errors. The latest wrong call occurred 2.67 seconds into its track. The white control errors reached a top-two score gap of 0.596. A large margin alone can therefore support a wrong call. These are correlated observations on one trajectory.

In the [agreement comparison](metrics/seed_start_summary_812.csv), allowing a single accepted label whenever both models shared its provisional leader still admitted 72 control errors and 44 contour errors. The strict rule requires unanimous publication for the first three seconds, then at least one accepted call with all provisional leaders in agreement. A track gap above 450 ms restarts the clock. This removed the observed primary errors at a cost in coverage relative to the most permissive combination. The strict rule still left one unexplained label in each arm and one partial-view call in the control arm. It recovered just 482 and 466 correct secondary calls respectively across 8,310 projected secondary exposures. See [per-clip results](metrics/seed_start_clips_812.csv).

The three-second rule was chosen after inspecting these errors. For the next training repeat, keep that rule fixed and compare seeds 811 and 813, seeds 812 and 813, then all three. Report both arms, missed and withheld observations, wrong labels and all-five coverage even if the rule fails. A new training seed tests sensitivity to training randomness on the same scenes. Independent flights remain necessary. These label-only comparisons exclude the inference cost of multiple primary masks.

#### When the wrong Diamond leads for several seconds

Run `python -m airwatch.sweep_sensitivity SweepSigns811 --rank SustainHD811 SustainLand811 --slow SlowHD811 --slow-search SlowSearchHD811`. This matches the three processing methods across the five physical finishes per maneuver. The two long-search arms must also share detection geometry. A signed score is the reference Diamond score minus the other Diamond score. Positive values favor the correct twin. These diagnostic comparisons use reference labels after recognition.

For the blue DA42 landing, 524 of 540 timestamps had scores in all fifteen streams. The [matched shifts](metrics/sweep_signs_shifts_811.csv) compare the blue score with the midpoint of stock and repeat scores. The reversal count includes only timestamps where both stock recordings favored the correct aircraft and the blue version favored the other twin.

| Motion history | Median signed shift | Reversals | Reversals on 454 common direct detections |
|---|---:|---:|---:|
| Short throughout | −0.468 | 57 | 42 |
| Long throughout | −0.371 | 122 | 115 |
| Long search and short silhouette | −0.513 | 13 | 11 |

The [candidate histories](metrics/sweep_signs_leaders_811.csv) cover all exposures. Streaks break on a different track, a changed leader, a miss or an unavailable score. Long history throughout produced an uninterrupted 122-frame wrong leader on the blue DA42 landing and 102 frames on the white DA62 departure. The confidence checks withheld those labels. Resolving every case after 90 consecutive identical candidates would risk publishing 46 wrong labels across those two clips. The long-search and short-silhouette combination had 340 withheld correct candidates at or beyond 90 frames and no such wrong candidates on these clips. That difference makes a fixed time threshold unreliable as the only safeguard.

#### A second silhouette for withheld calls

Run `python -m airwatch.motion_vote MotionInterior811 SlowSearchHD811 SlowHD811`. This offline screen requires identical track geometry and clocks. Each stream independently applies the half-rate startup rule, 50% outline coverage, 10% frame margin and local sea-level bound. If the short silhouette withholds a label, a long silhouette may supply a complete accepted observation only when both candidates agree. The interior variant requires 25% clearance for this extra observation. It leaves the original short calls untouched.

The [screening results](metrics/motion_interior_summary_811.csv) show 9,366 correct primary calls of 10,800, up 176 from filtered short silhouettes. Secondary correct calls rose by four to 2,953 of 8,310. The interior variant withheld 1,250 primary and 330 secondary labels on localized aircraft. It had no wrong assigned, partial-view or unexplained labels. With 10% clearance for both sources, 14 partial-view calls remained. The [clip results](metrics/motion_interior_clips_811.csv) show blue DA42 landing calls rising from 169 to 263, still well below the stock result of 526. The blue departure rose from 289 to 326.

These results combine saved model outputs on development recordings. They do not measure the processing time of two silhouette histories or establish performance on new weather and paint.

#### Running and timing both silhouette histories

The opt-in `--residual-fallback` flag in `airwatch.run` and `airwatch.score` requires `--sweep slow_search` and a paired silhouette model. One detector and tracker feed both classifiers. They reuse the neural networks serially and keep independent votes, startup times, clutter checks and retention histories. Both classifiers process every observation so that the long branch already has evidence when the short one abstains. An output selected from the long branch carries `residual_fallback: true`. The ordinary single-history path remains the default.

```powershell
$r = "Results/Recognition/weather"
$clip = "Results/Overnight/CoatStepE1920_DA42_landing_blue/00_DA42_landing"
$models = @("--weights","$r/Robust811/detail.onnx","--segment","$r/Edge811/mask.onnx","--outline","$r/TrafficMix811/outline.onnx","--pair","$r/Standard811/mask.onnx","$r/Standard811/outline.onnx")
$settings = @("--backend","cpu","--sweep","slow_search","--reference-gates","--crop-mode","polarity","--history","6","--recheck","--clutter-check","--startup-margin","--retain","--sustain")
python -m airwatch.run --recording $clip @models @settings --outline-coverage 0.5 --release-policy half_rate --min-msl-m 0 --frame-margin 0.1 --residual-fallback --decoder-threads 1 --output "$r/dual_example.jsonl"
python -m airwatch.fallback_timing FallbackTiming811
```

The native Full HD CLI replay matched all 863 archived decisions and metric availability flags over 540 frames of the blue DA42 landing. The [paired CPU benchmark](metrics/fallback_timing_811.csv) decoded each frame once, alternated which engine ran first, checked both engines against the offline screen and excluded the first 30 frames from timing. It measured only analysis, with two OpenCV threads and concurrent laptop training and replays.

| History | Calls over 540 frames | Median | p95 | Over 33.3 ms / 510 |
|---|---:|---:|---:|---:|
| Short | 169 | 39.90 ms | 57.25 ms | 427 |
| Short plus long | 263 | 51.56 ms | 75.36 ms | 510 |

This recovered 94 correct calls on one difficult paint pass at a 28% increase in total analysis time. Neither path sustained 30 Hz under this load. Independent real footage, other aircraft and different hardware still need validation.

#### Selective second silhouettes

Use `--selective-fallback` in place of `--residual-fallback` to evaluate a cheaper experimental policy. The second network pass runs when the short branch has a candidate with sufficient room around the box and either withholds the label or accepts it with a top-two score gap below 0.30. The same 25% clearance rule applies. Skipped observations still participate in the geometric clutter checks and count as missing silhouettes for backup coverage. They can affect future decisions, so the benchmark checks the entire label sequence.

```powershell
python -m airwatch.selective_timing Selective811
python -m airwatch.selective_timing SelectiveWhite811 --actor DA62 --phase departure --coat white
python -m airwatch.motion_vote WeatherVote811 SearchWeather811 SlowWeather811 --weather
```

The timing commands alternate the full and selective branches on the same decoded development frames. Each run checks the full branch against archived model decisions and verifies both sets of track geometry. The weather command instead compares the two complete histories offline and requires matching unfiltered development replays. It cannot reconstruct skipped network evaluations.

| Clip | Backup evaluations, full → selective | Inference p95, full → selective | Total time saved | Primary correct | Secondary correct |
|---|---:|---:|---:|---:|---:|
| [DA42 blue landing](metrics/selective_blue_811.csv) | 863 → 599 | 68.83 → 62.03 ms | 5.2% | 263 | 0 |
| [DA62 white departure](metrics/selective_white_811.csv) | 812 → 641 | 70.16 → 67.70 ms | 3.4% | 342 | 169 |

Both methods made the same type calls in these two clips. All 94 backup calls on the blue landing survived. The white departure used no backup calls in either run. Both methods were too slow for 30 Hz under the concurrent Windows workload. Across 1,020 timed frames per method, the full method exceeded 33.3 ms on all 1,020 and the selective method on 1,018. Leave this experimental until more independent cases establish the coverage cost.

#### Running a second silhouette on demand

The optional `--demand-fallback` mode for paired `slow_search` replays spends a second inference only when the first outline has a candidate but withholds the type, motion checks have passed and the detection has a quarter box of clearance on all sides. Skipped observations supply only detection geometry to the second branch. They still count against outline coverage. When an estimate is requested the second branch must produce a matching type from fresh imagery. The tracker and the first branch remain unchanged.

```powershell
python -m airwatch.selective_timing DemandBlue811 --demand
python -m airwatch.selective_timing DemandWhite811 --demand --actor DA62 --phase departure --coat white
```

These [paired Windows timings](metrics/demand_timing_811.csv) alternate which arm runs first on identical decoded Full HD frames. The control reproduced the stored interior fallback decisions. Both arms matched all tracking geometry. Each pass has 540 frames with the first 30 excluded from timings only. These comparisons precede the optional motion support filter.

| Flight | Full → requested backup samples | Correct primary calls | Median ms | p95 ms | Total analysis time saved |
|---|---:|---:|---:|---:|---:|
| Blue DA42 landing | 863 → 364 | 263 → 262 | 50.95 → 45.39 | 78.92 → 64.40 | 11.8% |
| White DA62 departure | 812 → 225 | 342 → 342 | 51.45 → 43.18 | 65.70 → 58.41 | 13.6% |

The on-demand arm lost one correct DA42 label. Both arms retained 169 correct secondary labels on the white departure and issued no wrong or unmatched labels on these two passes. Under concurrent load 1,008 of 1,020 timed on-demand frames exceeded the 30 Hz budget before rendering or delivery. The speed gain is insufficient for live Full HD at that rate.

#### Checking the same fallback across all finishes

Use the same publication policy in `material_cadence`, `score` and `run`. The timing preflight confirmed 540 simultaneous exposures at each of the four aircraft and flight phase combinations, with zero measured spread across five finishes. The preflight reads clocks only. Remove `--check` and supply a fresh run name for inference.

```powershell
$r = 'Results/Recognition/weather'
python -m airwatch.material_cadence DemandHD811 --check --stepped --save --edge 1920 --reference-gates --hz 30 --skew-ms 2 --backend cpu --weights "$r/Robust811/detail.onnx" --segment "$r/Edge811/mask.onnx" --outline "$r/TrafficMix811/outline.onnx" --pair "$r/Standard811/mask.onnx" "$r/Standard811/outline.onnx" --history 6 --recheck --clutter-check --startup-margin --retain --sustain --crop-mode polarity --sweep slow_search --release-policy half_rate --outline-coverage 0.5 --motion-support 0.5 --min-msl-m 0 --frame-margin 0.1 --demand-fallback
python -m airwatch.demand_delta DemandPaintDelta811 SlowSearchHD811 SlowHD811 DemandHD811
python -m airwatch.paint_fleet DemandPaintFleet811 DemandHD811
python -m airwatch.demand_delta DemandWeatherDelta811 SearchWeather811 SlowWeather811 DemandWeather811 --weather
```

The two delta commands require completed replays. The weather command also requires their tracking audits. The comparison checks all exposure times, IDs, image geometry, rays and recheck flags before measuring type changes. The paint path checks model hashes. Older weather summaries record only the second model pair's hashes, so retain the commands specifying the primary models.

The summary compares short, full and on-demand decisions under 50% motion support. Gains and losses use the full second silhouette as the reference policy. Misses count aircraft absent from the tracks, including misses in all arms. Withheld labels count localized aircraft without a published type. The changes file, when present, also records differences in metric availability. Timings come from the on-demand replay alone. Use the alternating timing tool for relative speed claims.

#### Sparse history under heavy rain

On the [development weather replay](metrics/demand_weather_group_811.csv), requesting the second residual only when needed recovered 5,027 of 5,347 rain primary exposures with zero wrong, 86 missed and 234 withheld. Secondary rain results were 813 correct, five wrong, 990 missed and 408 withheld across 2,216 projections. The resulting history can produce different decisions even when both methods see the same track.

All five errors occurred during the C172P departure on track 3 at frames 396, 397, 399, 400 and 403. The secondary DA62 was called DA42. Both full histories withheld at those times. The short silhouette gap was below 0.01 each time. The sparse second branch sustained the conflicting type with a gap of 0.100–0.106. These were the only five sustained backup calls across the 20 weather clips. The offline `demand_no_sustain` comparison withholds their type and dependent pose, leaving ordinary and retained fallback calls eligible. This screen was motivated by the observed errors. It requires an independent check.

There were no unmatched or duplicate publications. [Per-clip analysis timing](metrics/demand_weather_timing_811.csv) exceeded 33.33 ms on 8,123 of 10,735 frames across M4, M6 and heavy rain. The laptop switched to battery before this run completed. Use the paired replay for speed comparisons.

```powershell
$r = 'Results/Recognition/weather'
python -m airwatch.score --name weather/DemandWeather811 --groups WX_Heavy M4 M6 --stride 1 --save --backend cpu --weights "$r/Robust811/detail.onnx" --segment "$r/Edge811/mask.onnx" --outline "$r/TrafficMix811/outline.onnx" --pair "$r/Standard811/mask.onnx" "$r/Standard811/outline.onnx" --history 6 --recheck --clutter-check --startup-margin --retain --sustain --crop-mode polarity --sweep slow_search --release-policy half_rate --outline-coverage 0.5 --motion-support 0.5 --min-msl-m 0 --frame-margin 0.1 --demand-fallback
python -m airwatch.track_audit --name weather/DemandWeather811
python -m airwatch.weather_fleet DemandFleet811 SustainWeather811 SearchWeather811 DemandWeather811
```

#### Guarding the on-demand result

Add `--guard-demand` to a `--demand-fallback --sustain` run to keep only a bearing when the second branch would publish solely through sustained support. This optional final check runs after track and motion processing. It clears the class, range, position, attitude and dependent estimates. The observation retains the pixel location, direction, provisional candidate and score for diagnostics and records `demand_withheld=true`. Use `visual_model` for the accepted type. Never present `candidate` as a confirmed classification.

The [direct replay](metrics/guard_review_runtime_811.csv) checked every output field on all 1,104 observations in the C172P departure against the saved unguarded stream with only that final check applied. The guard removed the [five DA62 errors](metrics/guard_review_changes_811.csv) and their positions. Median CPU analysis took 36.68 ms and p95 took 45.95 ms with 345 of 536 frames over 33.33 ms. This measures the full analyzer on one clip with concurrent jobs. It excludes decoding, rendering and delivery.

Applying the same check to [15,736 saved observations](metrics/guard_review_clips_811.csv) across 20 development clips changed only those five. In rain the primary counts remained 5,027 correct, 86 missed and 234 withheld. Secondary coverage was 813 correct, 990 missed and 413 withheld. No assigned type errors or unmatched calls remained in this development set. Secondary coverage was only 36.7% of projected instances. The guard was chosen on these failures. Testing on other flights remains essential.

First generate the unguarded weather scores and tracking audit above. The first command below reruns inference on one clip. The verifier checks that replay and evaluates the entire development set from saved observations.

```powershell
$r = 'Results/Recognition/weather';$clip = 'Results/Overnight/WX_Heavy_departure/03_C172P_departure';python -m airwatch.run --recording $clip --backend cpu --sweep slow_search --weights "$r/Robust811/detail.onnx" --segment "$r/Edge811/mask.onnx" --outline "$r/TrafficMix811/outline.onnx" --pair "$r/Standard811/mask.onnx" "$r/Standard811/outline.onnx" --crop-mode polarity --history 6 --recheck --clutter-check --startup-margin --retain --sustain --decoder-threads 1 --output "$r/DemandWeather811/guarded.jsonl" --limit 540 --motion-support 0.5 --demand-fallback --guard-demand --outline-coverage 0.5 --release-policy half_rate --min-msl-m 0 --frame-margin 0.1
python -m airwatch.guard_review GuardAudit811 DemandWeather811 --verify-clip WX_Heavy_departure/03_C172P_departure --runtime guarded
```

#### Whole-fleet weather replay

These are development replays of ten 720p heavy rain passes, five 944 × 531 mixed M4 passes and five 720p rooftop M6 passes. All counts are correlated aircraft exposures. The interior fallback combines two recorded histories on identical tracks. It is an offline decision test. Only the individual sweeps have measured timings here.

```powershell
python -m airwatch.weather_fleet FleetSweep811 SustainWeather811 SearchWeather811 SlowWeather811
python -m airwatch.motion_vote WeatherVote811 SearchWeather811 SlowWeather811 --weather
python -m airwatch.coverage_study CombinedWeather811 --combined --weather SearchWeather811 SlowWeather811
```

| Heavy rain | Correct primary / 5,347 | Primary missed / withheld | Correct secondary / 2,216 | Secondary wrong / missed / withheld |
|---|---:|---:|---:|---:|
| Rank baseline | 4,980 | 91 / 276 | 51 | 4 / 1,737 / 424 |
| Longer search, short silhouette | 4,952 | 86 / 309 | 773 | 0 / 990 / 453 |
| Longer search, long silhouette | 4,867 | 86 / 394 | 815 | 31 / 990 / 380 |
| Interior fallback | 4,960 | 86 / 301 | 808 | 0 / 990 / 418 |

No primary label was wrong in these rain passes. [Matched angles](metrics/weather_sweep_group_811.csv) improved from 0.03296° to 0.03065° at p95 across 5,254 common primary detections and from 0.05411° to 0.04016° across 476 common secondary detections. The short silhouette still withheld 239 of 1,066 projected primary DA62 exposures versus 23 of 1,067 DA42 exposures. See the [per-type counts](metrics/weather_sweep_aircraft_811.csv).

The [interior fallback](metrics/weather_vote_summary_811.csv) covered 2,586 M4 primary exposures correctly, recovering 170 versus the short silhouette. It retained 2,625 correct M6 primary calls and removed all edge and unexplained calls across the three groups. Five wrong secondary calls remained in the [M6 DA62 departure](metrics/weather_vote_clips_811.csv). The short silhouette called a DA42 a DA62 on track 6 at frames 247–249, 252 and 256. The [release filters](metrics/weather_release_811.csv) did not resolve these errors. The long silhouette alone also made 122 incorrect M6 primary calls.

[Windows timings](metrics/weather_sweep_timing_811.csv) show 0, 2,437 and 4,638 of 5,347 rain frames over 33.33 ms for rank, short and long respectively. Runs occurred under different concurrent workloads. Rendering and delivery are excluded. The accuracy gain for secondary tracks still needs a faster implementation and a paced comparison.

#### Withholding labels after uncertain motion

Visual inspection of frame 247 in the M6 DA62 departure shows a building obscuring part of the right side of the secondary DA42 in the image. Its estimated width was 184 px against a projected full span of 121 px. The track accumulated 17 uncertain motion checks before the first wrong label. A useful silhouette score alone did not establish visibility.

`--motion-support 0.5` requires `--clutter-check`. After the final silhouette choice it measures the fraction of direct, assessed detections with resolved motion over the preceding second. Initial checks with insufficient history and local rechecks carry no vote. A gap over 450 ms resets the window. Low support keeps the bearing and drops the type and dependent estimates. This rule uses no building mask, camera position, aircraft label or external feed.

```powershell
python -m airwatch.motion_vote SupportWeather811 SearchWeather811 SlowWeather811 --weather --support
python -m airwatch.motion_vote SupportPaint811 SlowSearchHD811 SlowHD811 --support
```

| Interior fallback with 50% support | Primary correct / projected | Secondary correct / projected | Secondary missed / withheld | Correct secondary labels lost |
|---|---:|---:|---:|---:|
| Heavy rain | 4,960 / 5,347 | 804 / 2,216 | 990 / 422 | 4 |
| M4 | 2,586 / 2,683 | 604 / 1,327 | 650 / 73 | 15 |
| M6 | 2,625 / 2,705 | 622 / 1,544 | 639 / 283 | 3 |
| Full HD paint | 9,366 / 10,800 | 2,948 / 8,310 | 5,027 / 335 | 5 |

Across these development clips the filter removed the five wrong calls at a cost of 27 correct secondary calls. All primary counts stayed unchanged. Neither role had an assigned type error at 50%. The 25% threshold left one wrong secondary call and 75% suppressed more correct calls. See the [weather sweep](metrics/support_weather_811.csv), [paint sweep](metrics/support_paint_811.csv), [weather clips](metrics/support_weather_clips_811.csv) and [paint clips](metrics/support_paint_clips_811.csv). The filter was selected after examining these failures. It cannot establish that an aircraft is unoccluded.

The CPU replay below reproduced all 1,396 track decisions and metric availability at identical times. On the five wrong exposures support ranged from 5.6% to 30% and all five became bearing only. With concurrent training, median analysis took 38.77 ms and p95 took 87.83 ms. Of 541 frames, 432 exceeded 33.33 ms before decoding, rendering or delivery costs. These times cover the full analysis pipeline, including both silhouettes.

```powershell
$r = 'Results/Recognition/weather'
python -m airwatch.run --recording Results/Overnight/M6_roof_DA62/00_DA62_departure --backend cpu --sweep slow_search --weights "$r/Robust811/detail.onnx" --segment "$r/Edge811/mask.onnx" --outline "$r/TrafficMix811/outline.onnx" --pair "$r/Standard811/mask.onnx" "$r/Standard811/outline.onnx" --crop-mode polarity --history 6 --recheck --clutter-check --startup-margin --retain --sustain --decoder-threads 1 --output "$r/SupportWeather811/runtime.jsonl" --limit 541 --motion-support 0.5 --residual-fallback --outline-coverage 0.5 --release-policy half_rate --min-msl-m 0 --frame-margin 0.1
```

#### Comparing sweeps that produce different tracks

Use `airwatch.sweep_delta` to compare the same projected aircraft at the same scene time across two saved analyses. Each tracker assigns its own IDs. Misses by both arms stay in the denominator. Angles are compared only on shared primary matches. Timing columns come from each original inference run and are sensitive to other work on the laptop.

```powershell
python -m airwatch.sweep_delta FleetSustainDelta811 --change sustain --base RetainHD811 RetainLand811 --variant SustainHD811 SustainLand811
python -m airwatch.sweep_delta SlowDelta811 --base SustainHD811 SustainLand811 --variant SlowHD811
```

The first command checks the evaluator on an earlier change to the acceptance policy. The [paired counts](metrics/fleet_sustain_summary_811.csv) recover all 195 additional correct answers from previously withheld labels. None of the 9,063 previously correct primary answers were lost. The primary angular error p95 was 0.023192° in both arms across 10,609 common matches. The 500 correct secondary decisions and the [one unexplained label](metrics/fleet_sustain_unmatched_811.csv) were unchanged.

The [per-clip timelines](metrics/fleet_sustain_clips_811.csv) show that all gains came from two landings. The white DA62 gained 49 labels and its longest unanswered stretch shortened from 94 to 41 frames. The blue DA42 gained 146 labels, yet its longest unanswered stretch still lasted 223 frames, about 7.4 seconds. Across all four maneuvers, [simultaneous success under all finishes](metrics/fleet_sustain_paint_811.csv) rose from 1,200 to 1,372 of 2,160 scene ticks. Neither departure improved.

#### Decoding a saved UHD recording

Run `python -m airwatch.uhd_decode UHDDecode811` with a fresh output name. Before timing, the test checks all 540 native apertures against each other across decoder settings and verifies the normalized one-thread sequence against the earlier pixel study. All native hashes matched. To use the two-thread setting on the replay command above, add `--decoder-threads 2`. Saved recordings accept one through four threads. The default remains automatic.

| FFmpeg threads in test order | Frames/s | Median read ms | p95 read ms | Reads over 33.33 ms |
|---|---:|---:|---:|---:|
| 4 | 42.16 | 22.98 | 26.72 | 11 |
| 2 | 42.49 | 22.82 | 26.24 | 5 |
| 1 | 24.62 | 39.62 | 45.11 | 538 |

The [raw totals](metrics/uhd_decode_811.csv) include opening and closing the recording. First reads took 133–166 ms. This was one fixed-order trial per setting on Windows during other compute. Two threads look sufficient for file decoding. Rendering, inference, tracking and display were excluded. A serial pipeline would still have to add vision time to each read.

#### Reading one frame ahead during UHD inference

Use `--decoder-threads 2 --prefetch` on the saved recording command to overlap decoding with vision. A single reader can work on one subsequent frame while the current frame goes through the tracker. Slow analysis blocks further reads. This option is disabled by default and restricted to file replay.

Run `python -m airwatch.uhd_pipeline UHDPipeline811` once per fresh destination to reproduce the [four ordered trials](metrics/uhd_pipeline_811.csv). These use one OpenCV processing thread and two FFmpeg decoder threads throughout. Each trial starts with a fresh tracker and the joint native anchor and shape settings. The complete observation sequences hashed identically. Each scored 404 correct, zero wrong, 116 withheld and 20 missed on the 540 blue DA42 departure exposures. The angular error p95 stayed at 0.019967°.

| Trial | Read ahead | Frames/s | Decision interval p95, ms | Read start to decision p95, ms | Intervals over 33.33 ms |
|---|---|---:|---:|---:|---:|
| 1 | Off | 17.49 | 67.85 | 67.85 | 540 |
| 2 | On | 22.95 | 60.64 | 114.54 | 529 |
| 3 | On | 24.04 | 52.03 | 99.88 | 521 |
| 4 | Off | 16.65 | 71.50 | 71.49 | 535 |

Across equal frame counts, read-ahead increased throughput by 38% but lengthened the time each image spent in the pipeline. The two stages competed for CPU time during concurrent training and evaluation. Even the fastest trial exceeded the 30 Hz interval on 521 of 540 frames. Prefer this option for faster offline review. The measurements include file open, first decision and shutdown in overall throughput, and exclude loading network weights, rendering, writing results, display and scoring. This experiment does not establish live camera performance.

#### Where the UHD analysis time goes

Run `python -m airwatch.uhd_profile UHDProfile811` in a dedicated process. The profiler times nested calls separately and deducts each child's elapsed time from its parent. The [stage breakdown](metrics/uhd_profile_stages_811.csv) covers 540 frames of the same blue DA42 departure. Each stage's average includes zeroes on frames where it did no work. Shares use total analysis time and exclude decoding. Instrumentation adds overhead.

Preparing detector windows took 26.7% of analysis time (8.19 ms per frame), followed by detector inference at 15.3% and segmentation at 15.2%. Motion processing took 10.3% and resizing took 8.6%. The [serial profile](metrics/uhd_profile_summary_811.csv) reached 29.65 ms median and 37.16 ms p95 for analysis, before file reading. All observations hashed identically to the earlier pipeline run. Timings reflect concurrent laptop workloads.

The experiment `python -m airwatch.batch_profile BatchProfile811` applies one channel-independent Gaussian blur to a stack of crops. It alternates which implementation runs first on each batch. Across [2,815 paired batches](metrics/uhd_batch_profile_811.csv) with 18,474 windows, grouping reduced total preparation time by 18.1% and won in both execution orders. This saved about 1.47 ms per frame in the preparation step. Every float32 input and the complete observation digest matched. The benchmark runs both builders, so it cannot measure the change in standalone throughput.

On a single detail camera, add `--grouped` to the `airwatch.run` command to try this input builder. It remains opt-in. Both of the following tests checked the complete output hashes against the earlier joint UHD replay.

```powershell
python -m airwatch.grouped_timing GroupedTiming811
python -m airwatch.uhd_pipeline UHDGrouped811 --grouped-vs UHDPipeline811
```

The [paired analysis test](metrics/grouped_timing_811.csv) decoded each frame once and alternated which analyzer saw it first. Grouping saved 4.26% of total analysis time and was faster on 454 of 540 exposures. Analysis p95 dropped from 36.74 to 35.09 ms, with 87 frames over 33.33 ms compared to 155 previously. Both execution orders showed a saving. This excludes video decoding and rendering.

In the [separate file replays](metrics/uhd_grouped_811.csv), both methods used one-frame read-ahead and two decoder threads. The ordinary builder averaged 25.38 fps across the first and last trials. Grouping averaged 24.31 fps across the two middle trials. Decoder and analysis times varied under concurrent training. The paired compute advantage did not translate into a sustained throughput improvement in this run. Neither configuration maintained 30 fps.

#### Timing without video encoding

Use `python -m airwatch.transport_probe Transport811 --capture` to repeat the DA42 maneuver at all three sizes with a 30 Hz wall cap. Add `--edge 3840` for a single UHD check. This requires the matched Full HD control. These local trials still read and convert every delivered frame. They skip video composition and encoding. Only stills, metadata and timestamps are saved. No recognition runs on this stream.

The report separates renderer ticks, reader throughput, frame age and lost exposures. The `missing` count covers only the 540 planned scene slots. The `skipped` count covers lost serial numbers between the first and last received frames, including any overrun beyond the intended end time. A continuous result requires the complete 30 Hz scene grid with one closing timestamp, independent of wall speed. A capped readback benchmark cannot establish simultaneous recording and recognition performance.

#### Compact UHD transfer

Run `python -m airwatch.transport_probe Window811 --capture --window` for the centered 16∶9 gate. For the square control, use `python -m airwatch.transport_probe Square811 --capture --edge 3840`. Both request one 30 Hz camera with 4480-pixel static and moving sources. They leave the rendered lighting, filtering and aperture unchanged.

The optional `-OpticsWindowUHD` switch packs atlas rows 840 through 2999. Its `KDABFR03` header carries a 3840 × 2160 BGRA buffer, 33,177,600 bytes per frame, down 43.75% from 58,982,400. The two shared slots together save 49,152,000 pixel bytes. The subscriber sets `row_offset=840` so image consumers apply the vertical crop exactly once. The render target itself remains square. This mode is specific to a single offline UHD sensor and requires a rebuilt renderer. The older formats retain their original layouts.

The [first compact trial](metrics/window_transport_811.csv) delivered 19.82 fps with one missing exposure. A shader guard now skips distant unused rows on this UHD lens. It keeps 32 extra rows around the aperture for scattering, blur and color filtering. [Take 3](metrics/window_guard_811.csv) delivered all 540 exposures at 23.40 fps and 108.37 ms p95 frame age. Use `--first 3 --window` with the probe for that take. Take 2 predates the shader change. Both use a 2 × 2 sampling grid.

With `--first 3 --window --single-ray`, the [one-sample experiment](metrics/window_ray_811.csv) delivered all exposures at 13.78 fps. Its p95 frame age rose to 452.66 ms. Available memory fell below 1 GiB during the run. The changing system load prevents assigning these timing differences to shader work alone. Keep the four-sample grid for recordings. None of these probes ran simultaneous inference or established 30 fps.

### Five-seed Diamond check

```powershell
python -m airwatch.seed_stability SeedFive815 --seeds 811 812 813 814 815
python -m airwatch.paint_stability PaintFive815 --seeds 811 812 813 814 815
```

These [heavy rain results](metrics/seed_stability_811_815.csv) use the single foreground models and fixed weather clips described above. The percentages cover all visible primary exposures, including misses. The [paint probes](metrics/paint_stability_811_815.csv) count a switch only when both images received a label. An edit that causes abstention appears in the separate changed-answer counts.

| Model | Aircraft | Correct | Wrong | Abstained | Type switches after body edits | Type switches after tail edits |
|---|---|---:|---:|---:|---:|---:|
| Balanced | DA42 | 88.47% | 0.00% | 3.96% | 20 / 2995 | 0 / 4365 |
| Balanced | DA62 | 56.45% | 5.35% | 25.68% | 150 / 2101 | 15 / 2738 |
| Wide | DA42 | 90.10% | 0.00% | 2.32% | 2 / 3042 | 0 / 4523 |
| Wide | DA62 | 55.38% | 6.77% | 25.33% | 186 / 2010 | 18 / 2626 |

The Wide model has a slightly higher overall correct rate across all five aircraft types. Balanced has fewer wrong DA62 answers and fewer DA62 type switches under body edits. Report both Diamonds separately when evaluating the paired contour experiment. Variations in seed and paint reuse the same flight paths.

### Do different outline classifiers agree on the same mistake?

```powershell
python -m airwatch.family_vote FamilyRisk817 --seeds 811 812 813 814 815 816 817
python -m airwatch.paint_stability PaintSeven817 --seeds 811 812 813 814 815 816 817
```

The ten heavy rain passes are reused across seven training seeds. This diagnostic compares the single-mask full-rate baselines with a 1.2 s history. Within a seed, every row must have the same clip, frame, detection status, number of other tracks, angular error and anchor error across classifiers. The scoring files contain only the primary association. The vote uses published types and provisional labels. It has no aircraft report, target type or position input. These results cannot measure secondary errors, reconstruct full track identity or establish the runtime cost of a deployed ensemble.

Balanced, Wide and Twin share the Edge mask. The mixed group replaces Twin with Standard, trained with a different mask. Majority requires two published votes out of three. Unanimity requires all three. The [seven-seed totals](metrics/family_risk_811_817.csv) cover 7,462 DA62 exposures, including 936 common misses in every row.

| DA62 policy | Correct | Wrong | Withheld | Longest consecutive wrong run in frames |
|---|---:|---:|---:|---:|
| Balanced | 3,975 | 422 | 2,129 | 64 |
| Wide | 4,047 | 509 | 1,970 | 64 |
| Shared majority | 3,804 | 464 | 2,258 | 64 |
| Mixed majority | 3,960 | 442 | 2,124 | 64 |
| Mixed unanimous | 2,407 | 297 | 3,822 | 64 |

Mixed majority gained 341 correct calls and removed a net 36 wrong calls versus Balanced across the full fleet. On the DA62 it lost a net 15 correct calls and added a net 20 errors. Every one of the 297 unanimous DA62 errors labeled the aircraft DA42. Of those, 265 occurred on the landing. The [per-pass records](metrics/family_risk_clips_811_817.csv) locate the longest run at frames 146–209 of seed 811. At landing frame 198 the aircraft is fully inside the frame, nearly head-on and low contrast. All three heads called it DA42 under six seeds. Under seed 814 Standard withheld and both other heads called it DA42. A majority vote alone leaves the central Diamond failure unresolved.

The [image edit probes](metrics/paint_stability_811_817.csv) are separate, every-third-frame comparisons of individual models. Balanced switched on 244 of 2,859 jointly answered DA62 body edits and 47 of 3,565 tail edits. Including gains and losses of a published answer, 1,889 of 5,068 body comparisons and 2,348 of 7,602 tail comparisons changed. Corresponding DA42 type switches were 53 of 4,202 and one of 6,078. No combined vote was run on the edited pixels. The stepped material comparisons remain the stronger test of rendered finishes.

### What restored the DA62 landing label?

On [frames 146–209](metrics/low_gap_landing_812.csv) the six-second rank replay localized all 64 exposures. It made 23 ordinary correct calls, retained the correct label on 32 and withheld nine. The mark at frame 198 came from retention. The classifier still favored DA62 by 0.116, below the ordinary 0.18 requirement. On frames 210–299, the same replay withheld all 90 labels. The short silhouette with longer search withheld 46 of the first 64 and also withheld all 90 of the next interval. Zero errors here can conceal long interruptions. The contour model covered all 64 in seed 811 and only 34 in seed 812.

The [offline sensitivity screen](metrics/low_gap_summary_812.csv) keeps the existing three-second support requirement, five prior strong observations, twelve direct detections, width and motion checks. It considers reducing the final score gap for fresh direct views only. The proposed calls never feed subsequent decisions. The unfiltered inputs precede release and motion support filters. This is a label study with no recomputed pose or runtime estimate.

| Replay | Correct at 0.10 | Correct at 0.05 | Wrong at 0.10 → 0.05 |
|---|---:|---:|---:|
| Rain, rank, primary | 4,980 | 5,032 | 0 → 0 |
| Rain, longer search and short silhouette, primary | 4,952 | 4,984 | 0 → 0 |
| Full HD finishes, longer search and short silhouette, primary | 9,190 | 9,282 | 0 → 0 |
| Full HD finishes, seed 812 control, primary | 8,797 | 9,067 | 90 → 90 |
| Full HD finishes, seed 812 contour, primary | 8,615 | 8,854 | 61 → 61 |

The [per-clip checks](metrics/low_gap_clips_812.csv) show why the default stays at 0.10. On the M6 B739 departure, the long silhouette already published 122 wrong types. A 0.075 floor would raise this to 127 and 0.05 to 134. A 0.025 floor would also add two wrong calls to the white DA62 departure in the seed 812 control. Lowering the margin globally would amplify some persistent mistakes. For seed 813 repeat the 0.05 comparison against 0.10 without adjusting either floor.

```powershell
python -m airwatch.low_gap GapRain812 --weather SustainWeather811 SearchWeather811 SlowWeather811 Pair811ControlWeather Pair811ContourWeather Pair812ControlWeather Pair812ContourWeather --paint SlowSearchHD811
python -m airwatch.low_gap GapControl812 --paint Pair812ControlDeparture Pair812ControlLand
python -m airwatch.low_gap GapContour812 --paint Pair812ContourDeparture Pair812ContourLand
```

### Requiring a stronger history before a weak decision

Repeat each `low_gap` command above with a fresh destination and `--prior-gap 0.30`. This [additional screen](metrics/prior_gap_summary_812.csv) requires five earlier direct, ordinary calls with at least a 0.30 gap within the preceding six seconds. It resets support when the leading candidate changes, motion becomes uncertain, the target becomes too small or the continuous observation window breaks.

At a 0.05 final floor, the stronger requirement blocked all 12 additional M6 B739 errors. The 122 existing errors remained. The rank rain primary gain stayed at 52. The short silhouette retained its 32 extra correct primary calls in rain but lost all 31 additional correct secondary calls. On the Full HD short silhouette the primary gain fell from 92 to 64. At 0.025 the two additional white DA62 errors persisted. Keep the 0.10 default. For seed 813 report the guarded and unguarded 0.05 screens against that default.

### Compatibility

Keep the mask network input in float32. With NumPy 2 and OpenCV DNN 4.11, changing input precision when local contrast crossed the gain floor caused a previous mask to recur on different images. Rerun older benchmarks on the current code before using them for model selection.
