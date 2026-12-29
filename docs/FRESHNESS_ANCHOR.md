# When time uncertainty dominates optical accuracy

The [independent timestamp experiment](EPOCH_WITNESS.md) measures how additional timing evidence changes these results when tags are sparse, stale or biased.

**Half a second of hidden position age caused 2,092 false backward calls in 7,812 usable simulations with no position shift.** On exactly the same timing histories, the corrected camera estimate recovered zero of 7,812 forward 25 m shifts under that delay. At nominal timing it recovered 6,238. These are deliberate stress tests on nine simulated passages. They give no estimate of how often such delays occur in service.

[480 comparisons](metrics/freshness_anchor.csv) · [Matched positions](BOUNDED_ANCHOR.md) · [Source grouping](BALANCED_ANCHOR.md) · [Experiment](../airwatch/freshness_anchor.py)

## Keep the tag unchanged, make the position older

Replay the same 1 Hz report arrivals, losses, position noise, optical estimates and timing readings. Nominal report age varies from zero to 0.8 seconds. Keep the first five report epochs intact. For the final five, move the simulated state lookup back by a further 0, 250, 500 or 1,000 ms along the actual simulated trajectory. Do not change the reported epoch. This tests hidden age after a timing change. It does not test ordinary late delivery with a trustworthy timestamp.

Use the existing position comparison with at least three usable reports per window, a speed of at least 8 m/s on the runway axis, and a 20 m threshold on the late interval. The counterfactual shift adds a constant to both interval endpoints. Positive means reported ahead of the camera. The simulated aircraft is moving along the positive axis, so old positions can look like backward displacement or cancel forward displacement.

| Hidden age | False backward at zero | Unresolved at zero | Midpoint MAE (m) | Correct −25 / +25 m | Correct −40 / +40 m | Called backward at +40 m |
|---|---:|---:|---:|---:|---:|---:|
| None | 0 | 10 | 2.58 | 5,453 / 6,238 | 7,804 / 7,810 | 0 |
| 250 ms | 99 | 1,314 | 10.44 | 7,803 / 238 | 7,812 / 6,399 | 0 |
| 500 ms | 2,092 | 2,753 | 21.54 | 7,812 / 0 | 7,812 / 2,967 | 0 |
| 1,000 ms | 7,737 | 75 | 43.75 | 7,812 / 0 | 7,812 / 0 | 1,480 |

Guarded with a 4 m optical cap and paired time readings. Each row uses the same 7,812 histories of 14,080 scheduled. There were no forward calls at zero in these rows. At 500 ms the original optical anchor gave 1,785 false backward calls. Its positive nominal bias partly compensated this specific delay. Tuning the camera to retain that bias would depend on the unknown delay.

## Timing assumptions and abstentions

| Timing evidence | Nominal mean interval width (m) | Nominal unresolved at zero | False backward with 500 ms hidden | Unresolved with 500 ms hidden |
|---|---:|---:|---:|---:|
| Neither linked | 84.45 | 7,812 | 8 | 7,804 |
| Exposure only | 37.34 | 4,374 | 219 | 7,311 |
| Position age only | 53.44 | 7,511 | 238 | 7,375 |
| Paired | 6.23 | 10 | 2,092 | 2,753 |
| Paired with one extra second allowed | 50.80 | 7,812 | 0 | 6,583 |

Intervals bound image exposure minus reported position epoch in seconds. The unlinked envelope is [−0.55, 1.35]. With exposure only, add [−0.02, 0.82] to the measured exposure offset. With position age only, add [−0.60, 0.60] to the age reading. The paired estimate uses their sum with ±0.07 s allowance. The reserve extends only the upper endpoint by one second. It is a sensitivity test and presumes a hard limit on hidden delay.

A broad envelope can prevent incorrect direction calls simply by withholding a decision. With nominal timing the reserve left **every** unshifted case unresolved and recovered zero backward 25 m shifts. Its low midpoint error at 500 ms results from centering the extra allowance at that imposed delay. This does not resolve the ambiguity. The next test should use independent evidence of the age of the source position. The tower settings remain unchanged.

## Reuse and verification

```powershell
python -B -m airwatch.freshness_anchor Results/bounded.sqlite Results/balanced.sqlite Results/freshness.sqlite
python -B -m airwatch.freshness_summary Results/freshness.sqlite Results/freshness_anchor.csv
python -B -m airwatch.check_freshness_anchor
python -B -m unittest airwatch.test_freshness_anchor
```

Start from the two linked studies and fresh paths. The version 1 store contains 3,379,200 scheduled comparisons with method, timing channel, extra age in milliseconds, recording ID and draw. Join to the bounded parent on recording, method and draw for eligibility counts and failures. Null intervals denote unavailable outcomes. The local metadata links both parent hashes and upstream seeds. Motion, noise and timing realizations are shared across arms. The scorer verifies all nominal paired intervals to 0.000001 m and requires identical eligibility under every perturbation.

The public tables report `within` each detector and `across` both detectors on the same draw indices. The latter contains 3,729 usable histories. Each row uses equal weight per supported draw. Counts overlap across methods and delay levels. The `wrong_plus25` column means a backward call under a forward 25 m shift. Missing the correct direction also includes unresolved and inside-band outcomes. MAE measures the unshifted interval midpoint and cannot describe certainty by itself.
