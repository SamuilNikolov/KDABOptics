# A change in delay while timestamps are missing

**Holding the last delay through a gap can create an apparent displacement in either direction.** When reports became 500 ms older during an outage, a constant-delay rule gave 798 false backward calls. When the hidden age fell from one second to zero, it gave 5,567 false forward calls. Keeping a separate allowance for each missing timestamp avoided both errors but left most unshifted comparisons unresolved.

[840 comparisons](metrics/age_break.csv) · [Independent position timestamps](EPOCH_WITNESS.md) · [Estimator](../airwatch/age_break.py)

## One change is a strong assumption

Use the same 1 Hz observations, 4 m optical correction, matched draws and independent timing errors. Test three ways of handling unavailable age readings.

- **Reserve** allows each missing age to have 0–1 s of extra delay. It accepts each independent tag at its stated precision. **Prefer tags** uses only independently timed reports when at least three are available and otherwise uses that reserve.
- **Constant** estimates one extra delay from all available timestamps and applies its bounds to all missing timestamps. It requires at least one tag and withholds contradictory windows.
- **One change** tries every split between the five late packets. For each split, compute separate timing bounds for each side. Permit a full 0–1 s range on a side without measured timestamps. Take the lowest lower and highest upper displacement across all compatible splits. **Prefer split** uses only independent tags when there are at least three and otherwise applies the one-change rule.

Never choose a timing hypothesis based on which one gives a smaller discrepancy. The late window is complete before estimation. These calculations do not give an earlier real-time warning.

## Guarded results at 500 ms

The table uses a step to an extra 500 ms on the third of five late reports, with 40% independent missing probability for each tag. There are 7,812 matched histories from nine simulated passages. The first column counts support before classifying an interval as inside, unresolved or outside ±20 m.

| Method | Supported | False behind / ahead | Unresolved at zero | Correct −25 / +25 m | Mean interval width |
|---|---:|---:|---:|---:|---:|
| Three tagged reports required | 4,047 | 0 / 0 | 10 | 2,806 / 3,213 | 6.19 m |
| Reserve | 7,812 | 0 / 0 | 1,900 | 2,532 / 4,771 | 18.09 m |
| Constant | 2,350 | 33 / 23 | 274 | 1,078 / 1,502 | 9.60 m |
| One change | 7,812 | 0 / 0 | 1,344 | 3,266 / 4,980 | 15.16 m |
| Prefer tags | 7,812 | 0 / 0 | 1,887 | 3,074 / 5,016 | 17.08 m |
| Prefer split | 7,812 | 0 / 0 | 1,342 | 3,604 / 5,155 | 14.45 m |

The more favorable one-change results did not survive a different delay pattern. Keep only the first and last timestamps. Insert one second of delay on the middle three packets and remove it before the last tag. **Prefer split produced 3,348 false backward calls.** It excluded the actual timed calculation in 5,179 intervals. Prefer tags gave zero false directions, with 6,741 unresolved and only 249 correct forward 25 m calls. This is an example where the missing interior readings matter more than agreement at the ends.

### Which assumptions held?

When only the last three tags disappeared, prefer tags withheld direction on 4,152 unshifted cases as unresolved at the onset of 500 ms extra age and on 6,614 after recovery from one second. Both reserve and prefer tags had zero false directions across all seven tested patterns with independently bounded tags, in both detectors. The patterns reuse the same recordings and random draws. If the second timestamp repeats the primary stale epoch, prefer tags gives 2,100 false backward calls on Guarded with a steady 500 ms delay. These stress tests cannot justify a field alarm on a feed of unknown timing quality.

## Data and replication

```powershell
python -B -m airwatch.age_break_trial Results/epoch.sqlite Results/breaks.sqlite
python -B -m airwatch.age_break_summary Results/breaks.sqlite Results/age_break.csv
python -B -m airwatch.check_age_break
python -B -m unittest airwatch.test_age_break
```

Use the [versioned source-time archive](EPOCH_WITNESS.md#data-units-and-reproduction). The new store preserves 2,447,340 matched decisions across two detectors, seven delay patterns, five availability modes and six rules. It rechecks all 48 overlapping control arms at the level of each history. Use recording and draw to join `matched` to its parent. The tests table adds pattern, quality and rule. The `trials` view includes eligibility, feasible split count, timing status, interval endpoints and the reference correction. Unsupported parent rows remain in the source store.

- The reference recomputes the same median and estimated optical velocities with the simulator's exact elapsed times on the actual subset used. A `timing_miss` means that scalar lies outside the estimated interval by more than 0.000001 m. This is a check of the time calculation. It does not establish coverage of physical position, optical error or report noise.
- `timing_mae_m` is mean absolute distance of the midpoint from that reference. `mae_m` measures the absolute unshifted midpoint. `no_split` counts windows inconsistent with every single break, including for policies that ignore this test. A blank mean means no supported result.
- `all` uses the original eligible set per detector. `both` uses the cross-detector intersection. `cut` loses the last three tags. `edges` retains only the first and last. Recovery removes one second of age after two packets, pulse adds a second to the middle three and alternating adds a second to the second and fourth packets. All ages are synthetic. No tower defaults changed.
