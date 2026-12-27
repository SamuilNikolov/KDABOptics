# When camera pointing and hidden state age change together

The [combined age and yaw study](YAW_AGE.md) independently varies the onset of each error and evaluates signed allowances by displacement size.

The [static reference follow-up](LANDMARKS.md) tests whether separate measurements of the camera direction can recover the stable-camera result.

**A quarter-degree pointing change broke the original rule.** It flagged 141 of 1,200 unshifted histories above 10 m (11.75%). Another 450 ms of state age alone produced 76/1,200 (6.33%). With ordinary timing the count was 0/1,200. A camera can agree with a mistaken displacement if its own reference has changed. Treat the [streaming output](ANCHOR_STREAM.md) as an experimental diagnostic. Do not interpret a limit as evidence of a specific cause.

[Results](metrics/pulse/fault.csv) · [Frozen regression and calibration](metrics/pulse/optical_guard.json)

## What the alternatives cost

At the 2% development setting and a reporting cutoff strictly above 10 m, each method sees 21,600 shifted histories and 10,800 controls. Each of 1,200 groups includes all nine conditions. The last column counts groups with at least one overstatement above the reporting cutoff in any arm. The preceding column counts unshifted histories flagged at least once.

| Method | Supported shifts | Within 6 s | Controls flagged | Affected groups |
|---|---:|---:|---:|---:|
| Original joint | 3,459 | 2,493 | 242 | 254 |
| Veto | 3,412 | 2,443 | 240 | 252 |
| Recal | 374 | 233 | 4 | 14 |
| Normal | 369 | 230 | 4 | 14 |
| Fresh | 365 | 226 | 4 | 14 |
| Retrained | 473 | 291 | 3 | 5 |
| Orthogonal | 457 | 269 | 2 | 6 |
| Small | 234 | 146 | 0 | 1 |
| Large | 21 | 7 | 0 | 0 |

Retraining supported 2.19% of shifts, a loss of 13.82 percentage points (paired SE 0.55) from the original on this panel. It gained 0.46 points (SE 0.10) over recalibration alone. All three remaining control flags with retraining came from the quarter-degree change. At a zero reporting cutoff the retrained rule overstated in 11 groups and the original in 365. The simple veto failed to address systematic age and angle errors.

The original replay reproduced [the earlier dynamic study](ANCHOR.md) at all published cutoffs. In that separate study retraining cut support from 2,078 to 230 of 21,600 while reducing affected groups from four to zero. A blanket allowance can discard most of the useful measurements. Check the camera reference independently and bound source age before relaxing the limit.

## Synthetic interventions

The same camera association and keyed 1 Hz position pipeline runs on each arm. The spatial discrepancy is a persistent 10–65 m displacement that starts from three seconds before to three seconds after a random timing transition. We replay unshifted, forward and backward versions on the same observations, positions, velocity noise, timestamps, dropped reports and receipt jitter. The monitor never receives the imposed offset, timing condition, true identity or the programmed switch time.

* Ordinary has timing jitter without extra age. Sustained adds 100–750 ms of hidden age to both position and velocity. Extra adds another 450 ms, for 550–1,200 ms of additional age.
* Camera lag reuses observations about 400 ms older than their frame tags. Freeze repeats the last pre-transition frame for 1.5 s. Both keep the recorded frame times and simulated delivery schedule. Optical identity labels follow the copied observations for scoring. A correct identity can still come from a stale image.
* Yaw rotates every optical bearing about local up by a fixed ±0.10° or ±0.25° after the transition. Camera lag, freeze, yaw and drift each include sustained hidden state age.
* Drift adds a speed error ramping over two seconds to ±0.75–3.25 m/s. Combined includes extra age, camera lag, speed drift and a 2.5 s side receiver outage.

These are perturbations of recorded synthetic bearings, not a render of a malfunctioning sensor. No movement of the physical mount or network receiver is required.

## Checks and alternatives

All methods start with the [current-payload experiment](ANCHOR.md). The primary comparison tests the original frozen joint rule against recalibration of its final threshold. The alternatives are exploratory.

* **Veto** withholds the original claim if the image residual normal to projected travel exceeds 2.5 model error scales or if a linked bearing repeats to within 0.01 mm at the estimated distance. This catches literal duplicate directions. It can miss stale but changing images.
* **Recal** keeps the original fit and changes the final allowance. **Normal** and **fresh** calibrate with the normal-residual test alone or with both veto checks.
* **Retrained** learns the original joint regression again on these conditions. **Orthogonal** adds residuals across the direction of motion and a check of angular motion against integrated speed. Reconstruct the bearing direction from the reported direction of travel minus its projected component. Use the reported point to resolve the sign. Skip differential features for unstable near-broadside views or a discontinuous track.
* **Small** and **large** subtract an additional 450 ms of travel and the projection of a 0.10° or 0.25° pointing error from the original limit. These are sensitivity settings. They do not bound all camera or timing errors.

The first 24 development seeds fit the new models on 14 clips. The next 24 calibrate their cutoffs, using the maximum over all eligible prefixes, conditions and signs including the matched controls for each of 336 clip and seed combinations. No test observation is used to fit the new thresholds. We also rescore the previous dynamic panel with the new rules to check the cost under other conditions.

A supported history has at least one above-threshold lower limit in the correct direction, no excessive claim above that threshold, verified optical support and a quiet matched control. A statement is excessive if it exceeds the true discrepancy in its claimed direction. Unverified and early statements have zero credit. Each group is a clip and seed. Count a group only once even if several arms or times contain an excessive statement. The 2% development target refers to any positive overstatement across a group. It does not imply a field false-alarm rate. Paired standard errors use ten blocks of twelve seeds each, retaining the paired arms and the ten reused held clips.

## Reproduction

Start with the local optical cache and Anchor archive. Use fresh output names. Omit `--freeze` to use the published models.

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.optical_fault_trials "$r/Cadence836" "$d/Fault" --until $until
python -m airwatch.optical_fault_results "$d" "$d/fault.csv" --freeze "$d/optical_guard.json"
python -m unittest airwatch.test_optical_guard
```

The first and last saved blocks were 02:12:13 and 02:21:43 UTC on 27 December 2026, 9 min 30 s apart. The held panel contains 32,400 paired histories of up to 16 simulated seconds each, with repeated footage. These timings exclude the first block and analysis. The clips are synthetic and reused across studies. Seed uncertainty cannot measure generalization to a new airport or camera.
