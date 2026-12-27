# When a displacement and a timing error coexist

See the [age allowance comparison](STATE_SCREEN.md) for the tradeoff between false responses and missed shifts.

A 25 m shift produced a response in **494 of 800** trials when the hidden time change reinforced it and **54 of 800** when the same time change opposed it. In both cases the displacement and age changes happened together. Only **38 and 34** trials respectively achieved the stricter signed 5 m target with a quiet paired control. A strong response can be a poor distance measurement.

[Timing and displacement table](metrics/pulse/joint.csv) · [Direction and timing breakdown](metrics/pulse/alignment.csv) · [Earlier single-cause test](AGE_REPLICATION.md)

## What changes the result?

We held the camera, state ages, dropouts and velocity errors fixed and reversed the imposed spatial shift. This table uses both position and velocity ageing, includes onset and recovery and uses the existing estimate up to 3.5 s after the first response. Each row contains 800 histories with both signs and a paired zero-shift control. The timing offset here is zero. The CSV includes shifts two seconds before and after.

| Shift | Response reinforcing | Response opposing | Difference in points ± paired SE | Strict hits reinforcing / opposing | Control responses |
|---|---:|---:|---:|---:|---:|
| 15 m | 350 | 21 | 41.13 ± 3.95 | 5 / 0 | 128 |
| 25 m | 494 | 54 | 55.00 ± 4.37 | 38 / 34 | 183 |
| 40 m | 449 | 204 | 30.63 ± 2.94 | 32 / 28 | 115 |
| 60 m | 494 | 413 | 10.13 ± 1.79 | 36 / 38 | 145 |

At 15 m, **none** of the 21 opposing responses had the correct initial sign. At 25 m, 43 of 54 did. The age direction is known only during scoring. The "opposing" column includes partial cancellations and cases in which the age effect dominates. Different sizes use different noise draws. These are synthetic replay counts, not operating limits.

## Does a learned correction help?

Our primary comparison used a robust Huber regression trained to adjust the raw distance after the camera-supported decision. At +3.5 s the mean absolute error across **21,170 verified post-onset responses** fell from 10.43 to 10.04 m (paired change −0.391 m, SE 0.045). Of **67,200 shifted trials**, strict hits increased from 8,918 to 9,071 (+0.23 percentage points, SE 0.15). The gain was small relative to uncertainty. It gained 1,647 successes and lost 1,494.

| Additional disturbance | Raw hits | Huber hits | Change in points ± SE | Raw → Huber MAE |
|---|---:|---:|---:|---:|
| Standard noise | 2,962 | 2,864 | −0.58 ± 0.23 | 9.83 → 9.57 m |
| Velocity drift | 2,273 | 2,579 | +1.82 ± 0.32 | 10.83 → 10.03 m |
| Higher timing jitter | 1,522 | 1,499 | −0.14 ± 0.26 | 11.01 → 10.81 m |
| Receiver outage | 2,161 | 2,129 | −0.19 ± 0.26 | 10.23 → 10.01 m |

Each row contains 16,800 shifted trials. On fresh reports under standard noise the learned fit lost 70 strict hits (787 → 717 out of 2,400). In the velocity drift condition on fresh reports it gained 75 (560 → 635). The duration of the wait also matters. At the first response raw already had 9,070 strict hits overall, versus 8,941 for Huber. **Keep the raw estimate as the default.**

The revisions cannot recover a missed response or change the 3,497 responses among 33,600 zero-shift controls. With both fields aged, the unshifted response rate was 1,730 / 9,600. Fresh controls produced 13 / 4,800. A change in the observed state does not establish spoofing or jamming.

## Protocol

* Reuse 14 synthetic development clips and ten separate test clips, each up to 16 s. The 1 Hz API has a nominal 2 Hz side receiver, common position tokens, loss, repeats and variable arrivals. The original pulse schedule here uses its regular case without a queue change. State time has a shared offset up to ±80 ms and correlated jitter with 90 ms standard deviation. The higher jitter case uses 162 ms. The separate receiver outage lasts 2.5 s. The extra speed error ramps to a signed 0.75–3.25 m/s over two seconds.
* Position and velocity may both be fresh. Alternatively position, velocity or both age or recover at a switch 4.5–9.5 s into the clip. Hidden age is 100–750 ms. Each history gets both displacement signs and a control. Within a history the imposed signs use the same unit tangent. For the fully aged series it is the tangent at the older state epoch while stale. The other series use the current tangent. The score targets the signed injected distance.
* Fit on 60 seeds and inspect development results on another 36 with continuous 10–65 m magnitudes. Test 120 new seeds on the held clips with the four sizes and three offsets in ten complete blocks. Velocity drift and standard noise are represented during development. The extra outage and higher jitter are held out. Clips have appeared in earlier studies, so this measures timing replication and transfer within the simulator. Wall time from the first trial manifest to the last score archive was 10 min 22 s including overlapping development. The 100,800 test arms reuse short observations and are not independent flights.
* Score a strict hit only if the first response follows the step, its optical link is verified, both initial and revised signs are correct, the error is at most 5 m and the paired control stays quiet. A response on a stale zero-shift control counts against this spatial criterion even if the feed really was stale. The later horizon takes the latest available estimate, including unchanged estimates. Mean absolute error includes wrong signs among verified post-onset responses. Standard errors use paired block contributions, keeping clips, arms and disturbance variants together. They exclude uncertainty from site choice and training. Secondary comparisons are exploratory.
* The four timing curves span −800 to +800 ms in 50 ms increments. Compare constant acceleration using velocity alone, adding linked optical bearings, allowing piecewise linear velocity, and dropping the integration volume term. Half the prior mass is at zero. Positive lag places the older observations after the split, negative lag before. Report errors and correlated camera measurements limit this model. Motion alone, camera, flexible and profile corrections all reduced strict hits at +3.5 s.
* Learned alternatives use the curve shapes, speed and fitted speed biases, sample count, uncertainty and optical support. No raw displacement, true age, clip ID, sign label, injected size, paired control or absolute epoch enters the correction features. Add the predicted correction to the original signed distance. Besides ridge and Huber, a multi-output ridge estimates smoothed 5 m utility gains on a 2.5 m grid. Three variants require a predicted gain above 0, 0.05 or 0.15. These gains are uncalibrated.

## Reproduce with the local optical recordings

Use fresh output paths and a deadline within ten hours. Per-event inputs and recordings are local.

```powershell
$r = 'Results/Recognition/weather'
$until = [DateTimeOffset]::UtcNow.AddHours(2).ToString("o")
python -m airwatch.joint_fault_trials "$r/Cadence836" "$r/Joint" --until $until
foreach ($part in 'fit','tune','test') {
    python -m airwatch.joint_fault_scores "$r/Joint" "$r/JointFit" --split $part --until $until
}
python -m airwatch.joint_fault_results "$r/JointFit" "$r/joint.csv" --split test --learn
python -m airwatch.joint_fault_alignment "$r/JointFit" "$r/alignment.csv"
python -m unittest airwatch.test_joint_fault
```

For per-size and offset breakdowns of all revision methods, add `--detail` to the results command and use a new output path.
