# Testing a direction under hidden latency

The [first-report replay](BLIND_FIRST.md) tests how accurate a signed distance estimate is when a candidate first appears.

**The original two-fix detector flagged 289 of 10,800 controls when delays extended beyond its calibration range.** Of those, 284 came from the 3,600 controls with 1.2–1.8 s extra age. Requiring the neural estimate and the current optical ray to agree reduced those long-delay flags to 33 at the original calibration and two after including the broader ages in calibration.

This is a 1 Hz simulation with no position sample clock. The controls have realistic timing errors within the specified simulation model and no imposed spatial displacement. A discrepancy cannot identify a particular cause.

[All paired comparisons](metrics/pulse/blind_direction.csv) · [Frozen cutoffs](metrics/pulse/blind_direction.json) · [Magnitude model and intervals](BLIND_BAND.md)

## Longer delays

Each row includes 21,600 shifted histories, 10,800 matched controls and 1,200 groups of nine triplets. A group is affected by any excessive claim, including overstatement on a shifted history. A supported history has at least one directional lower estimate above 10 m in magnitude, no such estimate exceeding the current verified shift in that direction and a quiet paired control. The point estimate must also be accurate at the first qualifying release to count within 5 m.

| Calibration | Rule | Supported | Within 5 m | Controls flagged | Affected groups |
|---|---|---:|---:|---:|---:|
| Original | Learned pair | 5,968 | 1,257 | 289 | 243 |
| Original | Neural tail | 4,829 | 949 | 12 | 18 |
| Original | Ray guard | 6,253 | 1,236 | 33 | 59 |
| Extended | Learned pair | 4,110 | 772 | 21 | 15 |
| Extended | Neural tail | 3,463 | 759 | 0 | 0 |
| Extended | Ray guard | 4,214 | 877 | 2 | 5 |
| Extended | Network guard | 4,485 | 955 | 28 | 21 |

Under the original calibration the ray guard reduced control flags by 2.37 percentage points overall (paired SE 0.18) and 6.97 points at the longest delays (SE 0.50). Extending calibration reduced its support to 19.51% of shifts. Under extended calibration the network guard gained 1.74 points of support over the learned pair (SE 0.14) but flagged seven more controls. The false alarm and support tradeoff depends on the delay distribution.

## When the displacement clears or reverses

A separate panel holds extra age in the original 0.55–1.20 s range and repeats sudden age onset, recovery and a short age increase. For each timing pattern a displacement persists, disappears after three seconds or reverses after three seconds. All three variants share the same reporting errors, optical frames and onset. There are 7,200 shifted histories per displacement shape. A reversal counts as supported even if only one direction was observed correctly, provided every claim was supported. It does not certify detection of both directions.

| Calibration | Rule | Supported / 21,600 | Within 5 m | Affected groups / 1,200 | Histories with a claim after clearance / 7,200 |
|---|---|---:|---:|---:|---:|
| Original | Learned pair | 6,694 | 1,006 | 102 | 71 |
| Original | Ray guard | 5,974 | 1,098 | 200 | 171 |
| Original | Network guard | 6,672 | 1,254 | 75 | 40 |
| Combined | Learned pair | 527 | 30 | 2 | 0 |
| Combined | Ray guard | 3,393 | 594 | 6 | 5 |
| Combined | Network guard | 3,496 | 735 | 10 | 3 |

With combined calibration the network guard improved support over the similarly calibrated pair by 13.75 points (SE 0.75). It flagged zero controls. **Almost all precise estimates were large displacements.** Of 735 estimates within 5 m, 734 came from shifts of at least 65 m. Only three of 3,042 shifts below 25 m were supported, none within 5 m. Restricting alarms after clearance still costs substantial sensitivity.

## Methods

All methods use the [original optical eligibility check](UNTIMED.md) and only measurements available by the current release. Each subtracts a calibrated allowance. The neural point estimate stays on the reported side and at least as far as the reported lower estimate.

* The learned pair retains the original integrated motion correction and learned allowance. Linear and median use the Huber and neural corrections on the same eligible rows.
* Tail takes the neural quantile nearer zero, requiring agreement on direction. The ray guard limits this evidence to the current age-centered optical magnitude and scales the allowance using optical and motion uncertainty.
* The learned guard takes the smaller of the neural tail and the learned pair evidence before calibration. The network guard adds the same optical magnitude cap while retaining the original pair scale.

The original cutoff is rank 331 of 336 development group maxima across all releases. Extended takes the larger of the original and broader age cutoffs. Changing does the same with the clearance and reversal panel. Combined takes the maximum of all three. This is an empirical 2% development target. The three datasets reuse training clips. No claim of independent real-world coverage follows. The paired errors compare methods within the same calibration using ten blocks of twelve complete seeds.

## Reproduction

Use the [existing archives and frozen weights](BLIND_BAND.md). The new panel uses seeds 852000–852023 on 14 training clips and 853008–853127 on ten previously held synthetic clips. Choose fresh output paths.

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.untimed_change_trials "$r/Cadence836" "$d/UntimedChange" --until $until
python -m airwatch.blind_direction_results "$d" "$d/blind_direction.csv" --train --model "$d/blind_direction.json"
python -m unittest airwatch.test_blind_direction
```

The 9,072 development and 32,400 held histories each span up to 16 simulated seconds. Completed blocks spanned 03:31:54 to 03:37:50 UTC on 27 December 2026, 5 min 56 s excluding the first block, fitting and scoring. This overlapped the range study. Their wall times cannot be added.
