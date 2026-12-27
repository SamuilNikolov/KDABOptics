# Measuring small along-track shifts at 1 Hz

The [temporary age experiment](REBOUND.md) tests a separate approach when the measurement clock is unavailable.

**With a simulated independent position clock at 50 ms precision, the new camera-supported scan measured 273 of 600 shifts of 15 m within 5 m, up from 21.** That is 45.5% versus 3.5%, a paired gain of 42.00 percentage points (SE 1.89). One of 300 matched unshifted histories triggered versus zero before. Of the 273 hits, 264 arrived within six seconds. Among 318 verified post-onset responses the new scan gave the wrong sign once.

**The clock assumption dominates.** Without a separate measurement timestamp, the same screen responded on 780 of 1,200 unshifted histories. A 300 ms clock step alone also broke calibration. This experiment leaves the default detector unchanged. Neither receipt time nor the age of an API snapshot establishes the measurement time of a position.

[Aggregate results](metrics/pulse/fine.csv) · [Calibration parameters](metrics/pulse/fine.json) · [Timestamp intervention](STATE_STAMP.md) · [Previous scan](SPLIT_SCAN.md)

## What improved?

The primary comparison uses the first one- or two-boundary fit with a standardized magnitude above the calibrated threshold (`tag_z`) versus the existing camera path and level check (`reference`). Both see the same corrected positions. Each cell below counts strict hits among 600 shifts. The final column totals control responses among 1,200 histories. The 50 ms clock is shared across methods.

| Screen | 10 m | 15 m | 20 m | 25 m | Hits / 2,400 | Controls |
|---|---:|---:|---:|---:|---:|---:|
| Reference | 0 | 21 | 108 | 201 | 330 | 0 |
| Standardized magnitude | 85 | 273 | 299 | 249 | 906 | 18 |
| Penalize residual scatter | 82 | 252 | 301 | 310 | 945 | 15 |

The 25 m dip in the middle row warrants caution. The sizes use different timing seeds, and an early inaccurate indication consumes the only decision. Results compare screens within size. Across sizes, downweighting noisy fits gained 1.63 points (SE 0.65) over standardized magnitude. Removing the second boundary gave 914 hits versus 906 (+0.33 points, SE 0.25). A logistic model with additional image features gave 865 versus 848 for motion features alone (+0.71 points, SE 0.54). Both require image corroboration. The earlier frozen blend, trained for missing measurement times, retained only 78 hits here.

## Does it transfer to worse timing?

Each entry gives strict hits among 2,400 shifted histories followed by responses among 1,200 controls. The first rule uses a 50 ms calibration. The second uses a single boundary and a conservative threshold across five timing conditions. The latter comparison is exploratory.

| Condition | Reference | Standardized magnitude | Single boundary, union |
|---|---:|---:|---:|
| 50 ms | 330 / 0 | 906 / 18 | 701 / 0 |
| 100 ms | 272 / 0 | 683 / 266 | 616 / 21 |
| 50 ms then rounded to 250 ms | 291 / 0 | 756 / 145 | 641 / 4 |
| 50 ms and drifting speed | 259 / 0 | 801 / 56 | 606 / 12 |
| 50 ms and receiver outage | 235 / 0 | 747 / 12 | 549 / 0 |
| 50 ms and ±300 ms clock step | 107 / 62 | 258 / 642 | 340 / 317 |
| No measurement timestamp | 67 / 371 | 174 / 780 | 188 / 613 |

The union threshold alone on the original two-boundary statistic reduced 100 ms control responses from 266 to 26 at a cost of 128 hits. Even the conservative single-boundary rule failed under a clock jump or missing measurement time. A fixed precision setting cannot compensate for a bad clock. These results do not establish field false-alarm rates or distinguish interference from a timing error.

## Design

All cases include a hidden 100–750 ms age increase at a random time 4.5–9.5 s into the clip. The simulated measurement timestamp travels with the position and has zero-mean Gaussian error clipped at three standard deviations. Rounding uses an independently randomized phase. Reported velocity transports the point to its comparison epoch before association. The drifting speed bias builds over two seconds to ±0.75–3.25 m/s. The outage interrupts the keyed receiver for 2.5 s. A matched triplet has no shift or a persistent positive or negative along-track displacement starting two seconds before, at or two seconds after age onset.

For each released prefix, the [scan](../airwatch/split_scan.py) fits velocity-integrated position increments. All new rules require optical projection above 0.3, path gain above 0.15 and agreement on at least half of the post-change rays. The magnitude score is absolute fitted distance divided by its model standard error. The scatter rule divides it again by the square root of one plus residual scatter. The learned rules fit the probability of a verified post-onset signed estimate within 5 m. They omit pre/post counts, absolute times, identity, condition and simulator labels from inference. The first qualifying candidate wins. There is no retrospective choice of the best instant.

Fit on 24 development seeds and calibrate on the next 24 using 14 development clips. Collect each control's peak over the whole history, counting silence as negative infinity. Use either 50 ms alone or the maximum over the first five rows above. Take rank ceil(337 × 0.98) of 336 maxima, sorted low to high. Require a strictly greater score. The resulting 2% development target is not a guarantee. The last two rows did not participate in either fitting or calibration.

Evaluation uses 120 new timing seeds on ten other synthetic clips. A strict hit requires a verified first response on a shifted observation with the right sign, error ≤5 m and a quiet matched control. Silence, wrong association and early calls earn no credit. Conditional MAE uses all verified post-onset responses. The paired standard errors use ten complete blocks of twelve timing seeds, retaining all clips, clock variants and signs together. The same underlying clips recur across experiments. These are conditional timing uncertainties, not uncertainty over new airports, cameras or flight populations.

## Reproduce

Generating 168 checkpoints took about 4 minutes 28 seconds of wall time under concurrent load. The test includes 25,200 simulated histories capped at 16 seconds each. Local inputs and per-event records stay out of Git. Use a fresh output directory and the original optical cache.

```powershell
$r = 'Results/Recognition/weather'
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.fine_trials "$r/Cadence836" "$r/Fine" --until $until
python -m airwatch.fine_results "$r/Fine" "$r/fine.csv" --freeze "$r/fine.json"
python -m unittest airwatch.test_fine
```

Omit `--freeze` to evaluate with the published calibration. The CSV includes size and offset breakdowns. Columns ending in `_ref_pp` compare with the path reference. Motion and z comparisons use the corresponding calibration group, with the 50 ms group for both legacy methods.
