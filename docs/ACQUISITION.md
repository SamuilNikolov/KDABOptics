# Does the two-camera lock survive a late start?

## Protocol fixed before reviewing the new tracks

KD-368 extends [transfer testing](TWIN_TRANSFER.md) to three paths under both three-deck cloud and sunset. We use a C172P arrival, a DA42 departure and a B739 rollout near a taxiing A320neo. In the last shot the azimuths approach one another from A about eleven seconds in. The intended subject is defined for scoring only. This tests a single dominant pair, without an external target designation. There is no presumption the dominant pair is the intended subject.

- **Fixed** uses the unchanged first 60 slots, at least 30 compatible pairs and at least 1.5 times the next pair's support. **Retry** repeats the same trailing two-second vote every half second until six seconds, stopping on the first success. Never change the acquired IDs. Only later slots contribute to position or velocity.
- Compare intact data, hiding the first 1.5 seconds of A, hiding the first two seconds of both, independently dropping 20% of each stream, losing B from 10 to 10.8 s and replacing A's track IDs at 9 s. Apply masks to existing detections. This tests downstream behavior, without retraining or rerunning the front end.
- Count failed locks, paired observations near the intended aircraft, paired observations nearer a different aircraft after a previously correct assignment, solved 3D queries, contaminated solutions, scored 1 Hz trials and unshifted alerts. Count signed 40 m displacements recovered within 10 m across **all** opportunities, with and without a hidden age change. Keep a common report draw per subject across skies and treatments. Query times stay fixed, even for late locks.
- Treat these as paired stress tests on six replays. Masks, weather changes, correlated pixels and repeated reports do not create independent flights. A locked ID can still change subject inside a tracker. Inspect those cases separately.

## What happened

All 5,760 images arrived across the twelve 720p streams. Each eye observed a separate deterministic replay at 30 frames/s for 16 s, using the [local setup](PIXEL_PAIR.md). These are simulated, sequential views. The tracker was Guarded 811. Report data and truth entered after the fits. No tower defaults changed.

The frozen rule selected the intended aircraft in five of six intact pairs. It abstained on the overcast crossing. In that clip the taxiing and rolling aircraft each had 52 compatible slots in the opening vote. Neither had a majority. Sunset reduced visibility enough to drop the competing track from the vote. That made selection easier, even though the sunset range estimate was worse.

Two **exploratory** methods followed inspection of the crossing. Buffer keeps the retry decision and reuses the preceding two seconds of already observed rays for the motion fit. The first published result can never precede the lock. Moving also requires a valid optical motion fit with horizontal speed of at least 15 m/s before voting. On the overcast crossing, the two candidates had estimated speeds of 73 and 10 m/s. This filter targets a fast aircraft near slow traffic. It excludes legitimate taxi traffic and cannot resolve a tie between two fast aircraft.

### 1 Hz comparison coverage

Each entry counts [usable comparisons](metrics/acquisition.csv) out of 1,536 scheduled trials. Each replay contributes 256 report draws. The two report windows are 2–6 s and 10–14 s. Each needs three usable reports. The [clock comparator](../airwatch/strip_motion.py) fits the offset on the early window. The report simulation includes a uniform ±0.5 s clock offset, ±8 ms sampling jitter, correlated position noise and 15% random loss. Image masking is separate.

| Camera input | Fixed | Retry | Buffer | Moving |
|---|---:|---:|---:|---:|
| Intact | 917 | 917 | 1,153 | 1,336 |
| A missing first 1.5 s | 0 | 757 | 1,100 | 1,068 |
| Both missing first 2 s | 0 | 387 | 917 | 886 |
| Independent 20% slot loss | 626 | 626 | 1,025 | 1,192 |
| B missing 0.8 s | 847 | 847 | 1,068 | 1,182 |
| A replaced IDs at 9 s | 0 | 0 | 0 | 0 |

With both cameras late, retry acquired five pairs, buffer retained the same five and moving acquired all six. Moving sometimes took longer to establish velocity, leaving fewer early reports. After the ID reset all four methods stayed silent. Nothing in this test supports automatic reassignment.

The moving method had 2,436 post-lock paired observations out of 2,520 possible with intact input. All passed the [projected anchor proxy](PIXEL_PAIR.md#what-changed). No tested variant showed a switch to an alternative subject under the two-eye proximity test. This is limited evidence. A close projected center can pass even if the wrong features were used. Post-lock counts exclude buffered observations, while each solved query is audited against its entire support, including the buffer.

### Optical motion and displacement

The moving method solved 743 of 786 scheduled 3D queries across the six intact pairs. Mean absolute errors on solved queries were 4.37 m along the nominal runway, 0.41 m transverse, 0.27 m vertical and 1.73 m/s in along-runway velocity. These are errors against synthetic actor origins. Real camera calibration and the relationship between an image anchor and a physical antenna remain unverified.

| Intact moving method | Solved / 131 | Along error | Vertical error | Along velocity error |
|---|---:|---:|---:|---:|
| C172P, three decks | 126 | 0.71 m | 0.24 m | 0.46 m/s |
| C172P, sunset | 126 | 2.39 m | 0.22 m | 0.57 m/s |
| DA42, three decks | 126 | 1.45 m | 0.14 m | 1.77 m/s |
| DA42, sunset | 126 | 2.59 m | 0.16 m | 1.63 m/s |
| B739, three decks | 113 | 5.63 m | 0.18 m | 3.10 m/s |
| B739, sunset | 126 | 13.60 m | 0.68 m | 3.00 m/s |

The comparator estimates the **change** in along-track displacement, so a persistent absolute position error can cancel. With fresh reports and intact input, moving recovered 2,562 of 3,072 simulated ±40 m shifts within 10 m. The frozen rule recovered 1,778. Both had zero 20 m alerts on scored unshifted controls. Adding 150–800 ms of unobserved age in the late window cut moving to 660 recoveries. It produced 521 false alerts on 1,336 scored controls, including 178 of 229 on the sunset crossing.

### Timing sensitivity

We applied the [age bounds](AGE_INTERVAL.md#timing-sensitivity) to exactly the same [intact moving outputs](metrics/acquisition_age.csv) with added age. A wider bound can leave a control unresolved. An unresolved case is never counted as clear. Each signed column has 1,336 scored trials out of 1,536 scheduled. Positive means the report is ahead. The last column requires the entire displacement interval to stay within 10 m of the injected value. Translation symmetry gives the same count for both signs.

| Timing information | False alerts | Unresolved controls | +40 m detected | −40 m detected | Entire interval accurate per sign |
|---|---:|---:|---:|---:|---:|
| Ignore extra age | 521 | 0 | 815 | 1,336 | 330 |
| Additional age in 0–800 ms | 0 | 750 | 815 | 1,019 | 0 |
| Hypothetical age measurement ±200 ms | 0 | 124 | 1,275 | 1,273 | 604 |
| Hypothetical age measurement ±50 ms | 0 | 0 | 1,336 | 1,336 | 1,174 |

The two hypothetical sensors measure the extra delay once per trial with a bounded uniform error. Neither channel is present in the real recording. These are conditional sensitivity results, not field detection rates. Varying delays within each trial, incorrect age bounds and two fast targets remain open tests.

The [packet-level follow-up](TIMING_HINTS.md) tests changing age, partial metadata loss, systematic bias and reset fields on all 29 pairs.

## Reproduction

Follow [paired capture](PIXEL_PAIR.md#reproduce) using shots `trainer`, `roll42` and `crossing` with skies `three-decks` and `sunset`. Run extraction before replay. The two generators accept the six directories as arguments after the output path. The standalone check uses only the standard library and the public CSV files.

```powershell
python -B -m unittest airwatch.test_stereo_acquisition airwatch.test_transfer_fit
$pairs = Get-ChildItem Results/PixelPair/pair -Directory |
  Where-Object { $_.Name -match '^(trainer|roll42|crossing)_(three-decks|sunset)_1$' } |
  Sort-Object Name | Select-Object -ExpandProperty FullName
python -B -m airwatch.stereo_acquisition Results/replay.csv @pairs
python -B -m airwatch.acquisition_age Results/age.csv @pairs
python -B airwatch/check_acquisition.py
```
