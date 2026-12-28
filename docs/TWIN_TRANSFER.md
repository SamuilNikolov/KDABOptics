# Tracking two Diamond types under changing light

**In low sun, both cameras could follow the right airplane while the classifier still reported the wrong type.** Joint track selection put both anchors near the intended aircraft on every scored slot of the six Diamond approaches. The basic visual vote then mislabeled 213 of 420 backlit DA62 slots. Requiring wing-edge confirmation reduced that to one incorrect label, at the cost of many withheld labels on both types.

[Protocol](TWIN_TRANSFER_PLAN.md) · [Previous replay](AGE_INTERVAL.md) · [Real camera calibration sensitivity](FLIGHT_RESEARCH.md#does-a-better-pixel-fit-mean-better-range)

## Inputs and evaluation boundaries

Nine new pairs use 8,639 of 8,640 requested 720p frames from sequential Unreal replays. Daylight, cold-front and low-sun views repeat the same path per type. The DA42 and DA62 land on 07R. The B739 departs on 07L. Cameras, rendering and tracking use the same [local capture setup](PIXEL_PAIR.md). One cold-front Boeing frame was absent from camera A. No missing image was synthesized for scoring.

The initial methods and camera layout were frozen in commit `9d6e4d6`. The two-second selection and confirmation experiments below were designed after seeing the low-sun failure. They are exploratory. Anchor proximity is the [previous projection proxy](PIXEL_PAIR.md#what-changed). Correct type credit requires both camera anchors to pass it. The rendered paths, assets and report simulations are shared across comparisons. Thousands of adjacent frames do not represent thousands of flights.

## Frozen comparisons

The [size veto](metrics/transfer_pair_labels.csv) uses both measured widths and nominal aircraft spans. Each type has 2,880 scheduled camera slots. Only uniquely paired slots enter the veto. Incorrect counts include labels on suspect pairings.

| Aircraft | Paired | Correct before / after | Wrong before / after | Withheld after |
|---|---:|---:|---:|---:|
| DA42 | 2,282 | 1,358 / 1,358 | 256 / 256 | 668 |
| DA62 | 2,314 | 1,267 / 1,267 | 179 / 178 | 869 |
| B739 | 2,304 | 1,061 / 1,061 | 638 / 0 | 1,243 |

The upper bound suppressed all 638 incorrect Boeing labels while keeping the correct ones. It helped very little within the Diamond family. The strict two-sided check discarded 815 correct DA42 labels. The upper bound only withholds a physically implausible label. It never assigns a replacement.

The [wing-edge study](metrics/transfer_wing_trials.csv) combines the two eyes into one decision per scheduled slot. An absent pair, unresolved tip or silent classifier can yield no output. The visual rule accepts a lone label or two agreeing labels. The edge rule requires recent evidence of the twin family, then estimates type from both calibrated wing extents. The previous DA62 takeoff informed a fixed 0.8 m allowance for faint tips.

| Rule | DA42 correct / wrong | DA62 correct / wrong |
|---|---:|---:|
| Visual | 720 / 125 | 653 / 179 |
| Box widths | 0 / 71 | 0 / 0 |
| Uncorrected wing edges | 101 / 0 | 0 / 620 |
| Calibrated wing edges | 412 / 22 | 624 / 0 |
| Same calibration, measured widths −2% | 429 / 0 | 624 / 0 |
| Same calibration, measured widths +2% | 293 / 94 | 548 / 0 |

Each cell has 1,440 opportunities. The balance is missing or withheld. No edge rule classified the Boeing as a twin. The calibrated edges alone lost too many good DA42 labels. A small change in scale strongly altered the error count. Geometry is not a reliable standalone type classifier here.

## Follow-up after the low-sun failure

In both backlit Diamond passes, two tracks in A tied on early observation count. The first track selected by the original method was inconsistent with the intended airplane. The original guarded motion fit retained 45 and 51 suspect positions respectively. No two-window comparison survived in those cases. [Frozen age and pairing results](metrics/transfer_age_trials.csv)

The [joint rule](../airwatch/joint_pair.py) counts valid simultaneous correspondences between track IDs for two seconds. A pair needs at least 30 supporting slots and 1.5 times the runner-up count. It locks those two identities. It does not consult model names, flight state, runway station or reports. The original comparator selects A using seven seconds and lets B change identity. Both comparisons score slots 60–479. The original rule can therefore use future observations for the first five seconds of that scoring interval. [Joint results](metrics/transfer_joint_pair.csv)

- On the backlit DA42, the original rule had 197 paired slots with zero passing the intended-target check. On the DA62 it had 213 with zero passing. The new selection achieved 420 of 420 passing slots on each.
- On the backlit jet the joint rule could not establish a target. The original pairing had 197 usable matches. The joint rule is not universally better.
- In the cold-front Boeing pass, an incorrect light-twin prediction often contradicted the correct prediction from the other camera. Applying the upper veto before voting changed the joint vote from one correct and 28 incorrect to 389 correct and zero incorrect out of 420. Two slots lacked a pair and 29 had no usable label.

### Withhold conflicting classifications

[Confirmation results](metrics/transfer_stereo_confirmation.csv) combine joint selection and the upper size limit. Each row uses 2,520 post-startup Diamond slots, split equally between types. Confirmation never supplies a missing label or promotes a different type.

| Rule | Correct | Wrong | Withheld | DA42 correct | DA62 correct |
|---|---:|---:|---:|---:|---:|
| Visual vote | 1,772 | 213 | 535 | 988 | 784 |
| Withhold only on an explicit tip conflict | 1,723 | 84 | 713 | 939 | 784 |
| Require positive tip agreement | 1,065 | 1 | 1,454 | 352 | 713 |
| Require agreement across ±2% width changes | 883 | 0 | 1,637 | 204 | 679 |

The last rule withheld 65.0% of opportunities. An empty prediction must stay distinct from a confirmed type. All 213 original joint visual errors here came from one backlit DA62 replay. Repeating with new lighting, liveries, traffic timing and independent recordings is necessary before using any threshold in the tower.

## Motion and report comparisons

The [causal motion replay](metrics/transfer_stereo_opening_motion.csv) starts collecting after joint selection. It uses the previous [two-second trailing fit](PIXEL_PAIR.md#two-concurrent-image-streams) at 10 Hz and no identity replacement. Each pass has 131 scheduled positions. Startup consumes 15. The six Diamond passes yielded 696 of 786 scheduled estimates, all 696 after startup. Mean absolute errors on those estimates were 0.89 m along the runway, 0.18 m vertically and 0.69 m/s forward. The jet produced 232 of 393 estimates with 6.96 m along error. Errors use the simulator reference. This is a replay of cached detections and cannot establish live throughput or real-world accuracy.

[Report conditions](AGE_INTERVAL.md#timing-sensitivity) use paired 1 Hz streams, 15% packet loss, clock offset, correlated noise and ±40 m late steps. Each history is reused for both directions. Apply the early clock correction with no extra age channel. Successful shifts require correct direction, an error within 10 m and a clean association audit. The six Diamond passes schedule 1,536 controls and 3,072 shifts. The jet schedules 768 and 1,536 respectively.

| Traffic | Fresh false / scored | Added age false / scored | Fresh successful shifts | Added age successful shifts |
|---|---:|---:|---:|---:|
| Diamonds | 0 / 1,143 | 372 / 1,143 | 2,284 / 3,072 | 556 / 3,072 |
| B739 | 11 / 398 | 376 / 398 | 538 / 1,536 | 0 / 1,536 |

New hidden report age of 150–800 ms remains a dominant limitation. The type label never enters the position fit. These tests cannot establish spoofing or jamming. No tower defaults changed.

## Reproduce

Use the [paired camera setup](PIXEL_PAIR.md#reproduce) with shots `twin42`, `twin62`, `jet739` and skies `high-noon`, `cold-front`, `backlight`. The following commands show a single pair. Append the remaining eight directories to each CSV generator for the study. The first two checks validate the published tables with the standard library.

```
python -B airwatch/check_twin_transfer.py
python -B airwatch/check_age_interval.py docs/metrics/transfer_age_trials.csv
python -B -m unittest airwatch.test_wing_extent airwatch.test_transfer_fit
python -B -m airwatch.pair_labels Results/types.csv Results/PixelPair/pair/twin42_high-noon_1
python -B -m airwatch.wing_trials Results/tips.csv Results/PixelPair/pair/twin42_high-noon_1
python -B -m airwatch.age_trials Results/timing.csv Results/PixelPair/pair/twin42_high-noon_1
python -B -m airwatch.joint_pair Results/joint.csv Results/PixelPair/pair/twin42_high-noon_1
python -B -m airwatch.stereo_confirmation Results/confirm.csv Results/PixelPair/pair/twin42_high-noon_1
python -B -m airwatch.stereo_opening_motion Results/motion.csv Results/PixelPair/pair/twin42_high-noon_1
```
