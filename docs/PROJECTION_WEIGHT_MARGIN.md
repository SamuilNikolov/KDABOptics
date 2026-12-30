# Exposure and alignment error after calibrating image scores

**The weighted score gave 1,575 new forward warnings at nominal settings. Of these, 435 persisted for every permitted exposure choice and every translation in the proposed alignment allowance.** The corresponding numbers for a 25 m increase in reported height were 9,013 and 7,113. The same test also preserved 330 warnings on unchanged reports. Persistence in a single observed stream cannot establish that its coordinates were displaced.

[Design](PROJECTION_WEIGHT_MARGIN_PLAN.md) · [Results](metrics/projection_weight_margin.csv) · [Distance calculation](../airwatch/projection_weight_margin.py) · [Replay](../airwatch/projection_weight_margin_study.py) · [Tests](../airwatch/test_projection_weight_margin.py)

## What counts as a persistent response?

We used the original norm at five and the [three calibrated scores](PROJECTION_WEIGHT.md) without changing their thresholds. We allowed up to 25 ms of uncertainty per report in the requested exposure time. We translated the mean residual in the image by at most one unit after scaling by 1,000 divided by focal length. The translation acted on both streams before vertical weighting. At each timing choice we kept the chosen observations and membership fixed during translation.

A new warning must have a quiet baseline, a displaced warning and identical contributing reports. We required this for **every** timing and translation in the study. A single failure, including unavailable evidence, prevents a window from qualifying. This is a property of a particular window. Two windows can fail for different perturbations. The [single-offset comparison](PROJECTION_DIRECTION.md) illustrates the distinction.

## Guarded and shared timing

All 15,840 scheduled windows remain in the denominator for yield. Of 11,102 usable controls at nominal time, 11,092 stayed usable over the exposure interval. Each rule in the table uses its own control. The three calibrated rules had different control rates on held aircraft.

| Rule | Unchanged, nominal → persistent | 25 m forward, new → persistent | 25 m higher, new → persistent |
|---|---:|---:|---:|
| Original norm at five | 756 → 445 | 920 → 172 | 10,316 → 9,586 |
| Calibrated norm | 577 → 372 | 773 → 171 | 9,930 → 8,658 |
| Horizontal | 622 → 285 | 2,052 → 628 | 1 → 0 |
| Weighted | 641 → 330 | 1,575 → 435 | 9,013 → 7,113 |

Of the 1,575 forward events under weighting, 1,451 persisted with timing uncertainty alone and 517 with translation alone. The combined test left 435. None of the 1,140 lost events failed for lack of matched support. For the height comparison, eight lost support and 1,892 failed a score margin. With another 100 ms of hidden age the weighted score retained 298 forward responses and 337 control warnings. Applying it to Silhouette with shared timing gave only 18 persistent forward responses and 834 persistent controls.

The comparison on the same initial conditions is more restrictive. A common control must remain quiet under **all three calibrated rules**. The first five displaced rows use the same 9,058 windows. For a 25 m reduction in height, fewer projections qualified.

| Displacement | Common quiet | Calibrated norm | Weighted | Horizontal |
|---|---:|---:|---:|---:|
| 25 m forward | 9,058 | 24 | 239 | 510 |
| 25 m higher | 9,058 | 7,654 | 6,458 | 0 |
| 25 m behind | 9,058 | 8 | 171 | 433 |
| 25 m right | 9,058 | 8,012 | 9,028 | 9,058 |
| 25 m left | 9,058 | 8,384 | 9,058 | 9,058 |
| 25 m lower | 9,040 | 8,038 | 7,004 | 0 |

On the scheduled denominator, using each rule's quiet controls, weighting relative to the calibrated norm gained 393 persistent forward responses and lost 129. The difference was 1.67 percentage points pooled and 2.04 points with equal passage weights. Five passages gained and four tied. Omitting one passage gave 1.28–2.29 points and omitting one aircraft seed gave 0.94–2.62 points. For a height increase all nine passages lost responses. The equal-passage decrease was 7.35 points and ranged from 3.57 to 8.77 points when omitting one seed.

The common-set table conditions on quiet controls and so cannot predict the response rate for a new flight. These comparisons use measured anchors on simulated development recordings. The translation and timing limits are proposed [rooftop checks](ROOFTOP_VALIDATION.md). They have yet to be demonstrated on the site or a field camera.

## Why ordinary radial margins do not work for the weighted rule

Let $x,y$ denote the scaled mean residual and $a$ the fitted cutoff. The weighted decision boundary has semiaxes $a$ and $b=a/0.6$. A translation of a given Euclidean length does not generally produce the same change in weighted score. We therefore computed the shortest distance to the ellipse in the original coordinates.

Reflection into the same quadrant as the residual cannot increase distance. Write the boundary point in that quadrant using magnitudes $(a\sqrt{1-t^2},bt)$ for $0\leq t\leq1$. Its squared distance to the residual is

$$
D^2(t) = (|x|-a\sqrt{1-t^2})^2 + (|y|-bt)^2.
$$

Expanding leaves a positive quadratic coefficient $b^2-a^2$, a linear term, a constant and $-2a|x|\sqrt{1-t^2}$. The function is convex. We used bisection on the derivative, treating the axes separately. An interior residual must be strictly more than one unit from the ellipse to remain quiet. An exterior residual at distance exactly one can touch the ellipse and still warn. The norm and horizontal scores use the corresponding circle and parallel lines.

## Checks and reconstruction

```powershell
python -B -m unittest airwatch.test_projection_weight_margin
python -B -m airwatch.projection_weight_margin_study Results/alignment.sqlite Results/weight.sqlite Results/retiming.sqlite Results/report-projection.sqlite Results/pixel-clock.sqlite Results/margins.sqlite Results/projection_weight_margin.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The replay uses five private archives and requires fresh outputs. It recovered the earlier nominal decisions and the [four margin comparisons](PROJECTION_ALIGNMENT.md) for all original horizontal arms. An independent calculation assigned exposures by painting their eligible time intervals, projected each position by pinhole division and enumerated the 1,340,438 distinct exposure selections. It optimized the weighted score directly over unit translations in 732,069 near-boundary cases. All 37,532,264 per-selection rule decisions, including missing entries, and all 448 summary rows agreed.

The archive preserves offsets into the ordered selections, nominal indices, packet masks and per-rule codes. Codes 0 and 1 denote quiet and warning where translation can change the outcome, 4 and 3 denote persistent quiet and warning, and 255 denotes missing. The linked calibration archive preserves the training memberships. In the public data, `matched` requires matching packet support under the selected timing condition. The `raw` count requires a persistent warning on this support, while `response` additionally requires a persistent quiet baseline for displacements. The `norm` columns compare responses to the calibrated norm. The common columns concern the three calibrated rules only. Blank percentages have no applicable denominator.
