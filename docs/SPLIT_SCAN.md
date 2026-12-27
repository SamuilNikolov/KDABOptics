# Looking for a second change at 1 Hz

The [distance experiment](DISTANCE.md) trains a small network to score metre adjustments and measures how much the adjustment itself helps on identical first responses.

The [frozen transfer test](SCAN_TRANSFER.md) checks the same screens under ordinary timing, shared delay, changing speed error and irregular emissions.

A position discrepancy and an unreported change in state age may occur seconds apart. A one-step fit can merge them or miss the second. This experiment tests whether allowing two changes helps **without a measurement timestamp**. Equal and opposite shifts that cancel at the same update still cannot be recovered from positions alone.

[Study conditions](STATE_STAMP.md) · [Camera and age controls](JOINT_FAULTS.md) · [Aggregate results](metrics/pulse/split_scan.csv) · [Frozen model](metrics/pulse/split_scan.json)

## Held timing results

At a 2% development control target, allowing two boundaries increased strict hits from **1,677 to 1,787 out of 16,800 shifts**. This primary comparison gained 0.65 percentage points (paired SE 0.11). It also raised responses on 8,400 unshifted controls from 161 to 202 (+0.49 points, SE 0.23) and wrong directions from 12 to 51. Comparing at the same development target does not ensure the same false response rate on test.

| Screen | Control responses | Wrong sign | Signed and quiet | Also within 5 m | Within 5 m by 6 s |
|---|---:|---:|---:|---:|---:|
| Existing reference | 1,561 | 231 | 3,902 | 1,518 | 1,373 |
| One boundary | 161 | 12 | 4,989 | 1,677 | 1,666 |
| One or two | 202 | 51 | 5,126 | 1,787 | 1,766 |
| Motion features | 285 | 30 | 5,561 | 1,241 | 1,126 |
| Additional camera features | 247 | 26 | 5,642 | 1,269 | 1,134 |
| Distance model | 198 | 30 | 3,536 | 1,568 | 1,410 |
| Blended score | 236 | 31 | 4,471 | 1,876 | 1,703 |

The physical two-boundary gain came mostly from shifts **two seconds after** the nominal switch (607 → 699 strict hits). For simultaneous changes the gain was just 293 → 296. For shifts two seconds earlier it was 777 → 792. Each timing subset has 5,600 shifted trials. These totals include the baseline arm where there is no age change.

The additional optical features increased strict hits by 0.17 points (SE 0.19) over motion features. The blend gained 1.18 points (SE 0.25) over the single-boundary physical screen. In the 25 m subset it reached 312 strict hits against 36 for one boundary. Both results are out of 4,200 shifts. The blend also lost 99 strict hits at 60 m compared with one boundary.

**The mixture of conditions matters.** On age onset the blend improved strict hits from 138 to 275 and reduced control responses from 330 to 34 compared with the existing reference. In the baseline condition it lost 345 strict hits (708 → 363), saving just one control response (2 → 1). Six of seven simulated conditions include an age change. The pooled score gives these cases much more weight than a typical quiet stream might. We retained the existing default.

### Does waiting for another release help?

In an [exploratory repeat test](metrics/pulse/scan_repeat.csv) a compatible same-sign candidate had to appear on an earlier release 0.15–2.25 seconds away. The distance tolerance was the larger of 5 m and 1.5 times the root sum of squared fitted standard errors. Take the smaller score of each pair and keep the highest such score at the current candidate. Recalibrate each variant on the original development controls. The repeat CSV compares each rule to its own single-release counterpart.

At the 2% target, repetition raised strict hits for the camera direction model from 1,269 to 1,618 (+2.08 points, SE 0.29) and reduced control responses from 247 to 207. For the blend it dropped strict hits from 1,876 to 1,755 (−0.72 points, SE 0.34) while reducing control responses from 236 to 213. Repetition reduced two-boundary physical hits from 1,787 to 1,568. The effect depends on the score.

## Replay a single episode

```powershell
python -m airwatch.split_scan_stream --demo diamond cancellation --method blend --alpha 0.02
python -m airwatch.split_scan_stream --demo diamond hidden --method blend --alpha 0.02
```

This optional local replay uses the [two-receiver](TWIN_CLOCK.md) JSONL adapter. For another local episode use `--events file.jsonl --id TARGET`. A positive estimate means ahead along travel, a negative estimate means behind. A null response can mean weak evidence or missing coverage. Scores are screening statistics. They cannot identify the source of the discrepancy. The built-in examples illustrate input and output and are separate from the benchmark's single side receiver.

The first example returned +26.41 m for a +25 m injection. The second returned no response. A local check of 6,003 individual scores matched their batch decisions. On the development laptop, 180 monitor updates over repeated Airbus and Diamond example streams took a median 0.86 ms and p95 1.23 ms. This covers the monitor update including association against already processed bearings, candidate generation and model selection. It excludes decoding video, rendering, image inference, obtaining feed data and waiting for updates.

## Method

1. Keep the linked suffix of up to 12 accepted positions and delivered camera bearings. Require at least two observations before and after a candidate change. Integrate reported velocity using actual corrected packet times and fit along-track increments accounting for correlated position, velocity and timing errors.
2. Fit each possible single discontinuity. Also solve all pairs on the same observations, allowing one measurement between changes. Retain the best pair when the additional reduction in weighted squared error is at least 4. Discard individual candidates below 7 m or below 1.6 fitted standard errors. These thresholds are exploratory.
3. Check whether the observed image trajectory supports a smooth velocity-integrated path anchored at the last point before each candidate. Require projected signal above 0.3 noise units, median path advantage above 0.15 and agreement in at least half the post-change observations. No unlinked detections are accepted.
4. Test the single candidate first. If it does not pass, test the two fitted boundaries in time order. Emit only the first passing response per episode. An earlier mistake cannot be replaced by a better later answer.
5. The physical statistic subtracts 750 ms of travel from the absolute fitted change and divides by its estimated standard error. This allowance reflects the maximum simulated hidden age change. The fitted uncertainties do not account for every model error. Calibrate each screen on the maximum over the entire control episode, retaining silent episodes. A threshold is the ordered value at rank ceil((N+1) × (1−α)), accepting only strict exceedances.

### Alternatives

| Name | Candidates and score |
|---|---|
| reference | Existing path and level response, with unchanged detector thresholds |
| one | Single change only, physical statistic |
| both | Single or paired changes, physical statistic |
| kinematic | Logistic score for correct direction using motion and timing features after the image check |
| camera | Same target with nine additional image and path features |
| camera_one | Camera model restricted to single candidates at decision time |
| hit | Logistic score trained for correct direction and error within 5 m |
| blend | Product of the camera and hit scores, used only for ranking and thresholding |

The three logistic fits use 119,763 eligible development candidates. Correct direction requires a verified post-onset link. Training and evaluation separate metadata from observable features. Candidate selection sees no simulated onset, intervention labels, absolute time, clip identity, imposed distance, verified identity or matched counterfactual. The kinematic ablation still requires the common camera check.

## Interpretation and replication

The test uses new timing draws on the same ten synthetic test clips as other experiments. Development uses 14 different clips with 60 fitting and 36 threshold-selection seeds. Magnitudes are continuous from 10 to 65 m in development. On test, ten blocks of twelve seeds each cover 15, 25, 40 and 60 m at offsets −2, 0 and +2 s. The seven conditions match the [state timestamp protocol](STATE_STAMP.md). No simulated position measurement timestamp enters any detector here.

A paired success requires a verified first response after onset with the correct sign and a quiet zero-shift control. The strict score additionally requires error at most 5 m. Early, wrong, unverified and silent histories stay in the denominator. Each threshold is calibrated separately to target 0.5%, 2% or 5% of development controls. These are not guaranteed test rates. The reference has no such target. The CSV reports paired differences versus one at the same target, the legacy reference and the kinematic model. Standard errors resample neither views nor aircraft. They measure variation across ten paired timing blocks with all shared conditions retained. The reference's own difference columns are zero by convention.

```powershell
$r = 'Results/Recognition/weather'
$until = [DateTimeOffset]::UtcNow.AddHours(2).ToString("o")
python -m airwatch.split_scan_trials "$r/Cadence836" "$r/Scan" --until $until
python -m airwatch.split_scan_results "$r/Scan" "$r/scan.csv" --split test
python -m airwatch.scan_repeat "$r/Scan" "$r/repeat.csv" --split test
python -m airwatch.split_scan_stream --fit "$r/Scan" --model "$r/scan.json"
python -m unittest airwatch.test_split_scan
```

Use fresh output names and the original local optical cache. The archived model contains fitted coefficients, scaling and cutoffs. All candidate histories stay local. The first manifest and final test archive were 7 min 46 s apart on the laptop, with other studies running. All 25,200 test arms reuse short synthetic clips of up to 16 seconds.
