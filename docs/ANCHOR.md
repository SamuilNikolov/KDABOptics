# Can the latest camera ray tell us whether the error is still present?

**Limit on interpretation.** In a [follow-up test](OPTICAL_FAULTS.md), a 0.25° pointing change caused the same rule to flag 141 of 1,200 unshifted histories above 10 m. The estimates below assume a more stable camera and narrower state age range.

[Run the incremental replay](ANCHOR_STREAM.md) on the bundled Diamond and Airbus clips or a short local keyed trace.

**The joint rule supported a current displacement above 10 m on 2,078 of 21,600 shifted histories (9.62%), up from 314 (1.45%) for the recalibrated step detector.** The paired improvement was 8.17 percentage points (SE 0.44). Four of 1,200 held groups contained an overstatement above 10 m, compared with none for the step rule. The joint rule made no claims above 10 m on 10,800 unshifted controls, but five shifted histories contained an excessive claim. It supported 1,009 histories within six seconds.

[Aggregate results](metrics/pulse/anchor.csv) · [Geometry groups](metrics/pulse/anchor_geometry.csv) · [Frozen models](metrics/pulse/anchor_floor.json) · [Why the step estimate can fail](HISTORY_FLOOR.md)

## Sensitivity and tradeoffs

All counts below use the 2% group calibration and a reporting threshold strictly above 10 m. The first two columns split supported histories by the direction of the initial simulated error. Each sign has 10,800 opportunities. The right column counts groups with at least one excessive claim across nine conditions, both signs and controls.

| Rule | Initially ahead | Initially behind | Affected groups / 1,200 |
|---|---:|---:|---:|
| Step | 169 | 145 | 0 |
| Ray | 409 | 584 | 3 |
| One-sided | 1,546 | 244 | 3 |
| Wide | 1,764 | 444 | 17 |
| Two | 343 | 488 | 0 |
| Intersection | 552 | 499 | 8 |
| Fit | 771 | 869 | 1 |
| Joint | 1,146 | 932 | 4 |

Wide recovered more shifts than joint, but generated 35 claims on controls and overstated 108 shifted histories. One-sided heavily favored forward discrepancies. Joint was more balanced. Across **all positive limits** the joint estimate exceeded current directional truth in nine groups. These are empirical results. The study cannot establish operational safety or identify interference.

The step rule obtained 308 of its 314 supported histories in the reversal condition. Joint also supported 132 of 2,400 gradual five-second changes, 108 brief errors and 214 gradual shifts under repeated hidden delays. The projected viewing direction matters. Joint supported 1.98% in the low-projection group, 12.77% in the middle and 11.11% in the high group. Most shifted histories remain unresolved, especially near head-on. The default detector remains unchanged.

## What the camera measures

For each delivered linked exposure let **q** be a unit vector tangent to the image sphere along projected travel. Let **g** be the projection of the travel unit vector onto **q**. This dimensionless quantity approaches zero when an aircraft flies straight toward or away from the camera.

Transport the reported position from its comparison epoch to the exposure using the reported velocity. Subtract the camera origin, take the dot product with **q** and divide by **g**. This gives the signed along-track adjustment implied by the bearing if all error lies along travel. Other error components, inaccurate velocity, association and optical bias can affect it. The score is not an independent measurement of absolute range.

Use only currently linked rays with **g ≥ 0.075**, speeds of 8–90 m/s and exposure gap at most 250 ms. Scale the uncertainty by the root sum of squares of 3 m and 0.35 milliradians times range, divided by **g**, then include 90 ms of travel in quadrature. These are simulation settings. For example, at **g = 0.15**, a 3 m transverse error alone projects to 20 m along travel.

* **Step** uses the earlier history fit and 750 ms travel budget, recalibrated on the same development set.
* **Ray** adds 250 ms of travel to the signed projection and allows another 750 ms in either direction.
* **One-sided** uses the raw projection. Older states can explain apparent backward displacement. Allow up to 1.35 s of travel for negative values and no extra age budget for positive values. Both directions retain a fitted noise allowance. **Wide** additionally requires **g ≥ 0.20**. **Linked** requires the step fit's optical checks.
* **Two** requires agreement between two successive linked rays and uses the smaller corrected magnitude. **Intersection** requires agreement with the step fit and keeps the smaller magnitude. Both subtract the 750 ms travel budget.
* **Fit** learns the upper quantile of normalized overstatement using the current projection and the preceding linked observation if present. **Joint** adds features from the plain history fit. Both use the corrected ray distance. All fitted allowances are nonnegative.

Only the first 24 development timing seeds on 14 clips train the regressions. Another 24 seeds calibrate every method at the same nominal target. Use the worst overstatement across all eligible releases, three paired arms and nine conditions for each clip and timing draw. The 2% rule uses rank ceil(337 × 0.98) of 336 maxima. No timing scenario, position error, event onset, identity or later exposure enters the score.

The [whole-episode definitions](HISTORY_FLOOR.md#scoring-every-prefix) also apply here. A claim concerns the latest released payload. A shifted history gets credit only if every statement above the reporting threshold stays within its true current directional displacement, at least one statement qualifies and its matched control stays quiet. Unverified links get no credit. The two starting-direction columns refer to the initial injected sign, including for errors that later reverse. Neither a discrepancy nor a bound identifies the cause.

The geometry table stratifies after scoring, using the median **g** on each matched unshifted control. Low is below 0.12, middle is 0.12 to below 0.18 and high is at least 0.18. Missing control links are separate. This describes the available scenes. It does not isolate a causal effect of moving the camera.

The 120 test seeds are fresh. They reuse ten held optical clips. The 32,400 histories span up to 16 simulated seconds each. Paired standard errors use ten complete timing blocks, with all conditions, signs and clips kept together. A separate replay checked 378 development histories against the dynamic simulator. The 2,315 shared candidate rows matched at archived precision, including the current and historical truth columns.

## Reproduction

Use fresh output names with the original local optical cache. Omit `--freeze` to reuse the published parameters.

```powershell
$r = 'Results/Recognition/weather'
$d = "$r/Forward10"
$until = [DateTimeOffset]::UtcNow.AddHours(1).ToString("o")
python -m airwatch.anchor_trials "$r/Cadence836" "$d/Anchor" --until $until
python -m airwatch.anchor_results "$d/Anchor" "$d/anchor.csv" --geometry "$d/geometry.csv" --freeze "$d/anchor_floor.json"
python -m unittest airwatch.test_anchor
```

Generating the checkpoints took about 8 minutes 16 seconds of wall time under concurrent load.
