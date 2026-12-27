# Can reported velocity expose the hidden delay?

**The strongest combined screen at the stricter setting distinguished 10 of 1,200 matched cases while flagging 47 control groups.** The velocity-only screens recovered none under the same scoring rule. These experimental classifiers are inadequate for declaring a displacement. They predict a particular synthetic event and cannot identify a cause or estimate its magnitude.

[Scores and paired uncertainty](metrics/pulse/cancel_velocity.csv) · [Model parameters](metrics/pulse/cancel_velocity.json) · [Cancellation challenge](AGE_CANCEL.md)

## Evidence available at the decision

At each release, take five consecutive retained optical matches with no reset after the first, usable ray geometry and gaps of 0.25–3.25 s. There were 1,039 of 1,200 shifted histories with any qualifying window. No aircraft identity, absolute time, true timing change, true velocity or future window enters the scores.

* **Kink** estimates along-track acceleration on three increments and tests whether a 0.9 s age jump better explains the fourth. Take the maximum across possible jumps.
* **Velocity** fits regularized logistic regression to velocity changes, transverse magnitudes, slopes, innovations and kink scores.
* **Motion** fits the same model to position change minus integrated reported velocity, scaled by speed.
* **Camera** uses a projected, uncertainty-scaled position residual with a nominal 250 ms adjustment. Even the velocity and motion variants require successful camera association.
* **Joint** concatenates those three feature sets. **Interaction** adds products and weights velocity surprises by how small the position change residual is.

Training uses 6,357 windows including 1,189 positives on 24 new seeds and 14 development clips. Only verified, post-onset 0.9 s forward windows are positive. The other windows from that arm and all three control arms are negative. The next 24 seeds on those clips set two cutoffs from the maximum score across the three control histories in each matched group. The 2% and 10% settings are development targets. Neither is a guaranteed rate on new clips.

## Results at the 2% setting

| Screen | Groups with a control hit | Forward first hits | Verified post-onset | Supported | Supported by 6 s |
|---|---:|---:|---:|---:|---:|
| Kink | 41 | 7 | 7 | 0 | 0 |
| Velocity | 39 | 16 | 16 | 0 | 0 |
| Motion | 14 | 11 | 11 | 0 | 0 |
| Camera | 11 | 11 | 10 | 4 | 2 |
| Joint | 47 | 23 | 23 | 10 | 7 |
| Interaction | 37 | 17 | 17 | 5 | 1 |

Support here requires a verified first hit after onset and **no** hit on any matched control at 0, 0.9 or 1.8 s extra age. There is no signed distance bound in this experiment. At the looser setting the interaction model recovered 44 cases but flagged 183 control groups. Its supported difference from kink was 3.67 percentage points (paired SE 0.42). SEs use ten blocks of twelve held seeds. The same ten synthetic test clips are reused. Treat these comparisons as exploratory.

The joint model's full-history maximum outranked the 0.9 s delayed control in 87.38% of pairs, but outranked the normal control in only 46.08%. Each tie counts half, including unavailable pairs. This retrospective diagnostic is separate from the causal first-hit test. A model can look effective if every negative example is delayed. Ordinary timely reports must remain in the benchmark.

## Replay

Use the [AgeCancel archive](AGE_CANCEL.md) and fresh output files.

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.cancel_fit_trials "$r/Cadence836" "$d/CancelFit" --until $until
python -m airwatch.cancel_velocity_results "$d" "$d/cancel_velocity.csv" --train --model "$d/cancel_velocity.json"
python -m unittest airwatch.test_cancel_velocity
```

The 48 development seeds (857004–857051) generated 18,144 histories of up to 16 simulated seconds, including the two unused offset conditions per age. Only coincident changes are scored. Completed blocks spanned 03:50:33–03:53:05 UTC on 27 December 2026 (2 min 32 s excluding the first block, fitting and scoring). This overlapped the held archive run.
