# How extra report age changes a warning on the same images

**An additional 100 ms of unreported age reduced the number of new warnings for a 25 m forward displacement. It increased the count for a rearward displacement.** The direction of each effect held under every allowed selection of images within the timing experiment. The counts apply to the retained comparison windows in nine simulated passages.

[Plan](PROJECTION_AGE_PAIRS_PLAN.md) · [Paired counts and sensitivity ranges](metrics/projection_age_pairs.csv) · [Calculation](../airwatch/projection_age_pairs.py) · [Replay](../airwatch/projection_age_pairs_study.py) · [Supplementary figure](../airwatch/projection_age_figure.py)

## What was held fixed

The original 1 Hz replay used a nominal age of 500 ms with jitter up to 50 ms in either direction. A second replay sampled the target trajectory 100 ms earlier, preserving the jitter, position noise, packet losses, delay estimate, receipt schedule and optical track. Course-relative displacements use the simulated course at each represented epoch. Both versions use the same choice of comparison image for each report.

The [timing experiment](PROJECTION_JITTER.md) allowed the requested image time to vary by up to 25 ms per report. This comparison required at least two reports in a four-report window, with the same reports contributing to each of the four scores at each choice. Those scores compare the original and older streams, each with and without the displacement.

Of 15,840 scheduled Guarded windows, 11,092 met this criterion. The exclusions comprise 4,738 already unavailable at the original alignment and ten more that could lose support under retiming. No further exclusions resulted from differing packet masks. All nine passages contributed. Silhouette retained 11,178 windows. These sets differ across trackers.

## Paired decisions at the original image timing

A new warning requires a quiet stream before displacement and a warning after applying the displacement. An age-related loss means a window met this definition at the original report age but ceased to meet it at the greater age. A gain is the reverse. The unshifted row tracks the warning itself.

| Report displacement | Original age | Additional 100 ms | Gained | Lost | Net change |
|---|---:|---:|---:|---:|---:|
| Unchanged | 754 | 768 | 42 | 28 | +14 |
| 25 m forward | 920 | 698 | 28 | 250 | −222 |
| 25 m behind | 809 | 982 | 215 | 42 | +173 |
| 25 m left | 10,338 | 10,324 | 28 | 42 | −14 |
| 25 m right | 10,338 | 10,324 | 28 | 42 | −14 |

All rows use the same 11,092-window denominator. On this set the 25 m forward response fell from 8.29% to 6.29%. The net change of −222 hides 28 gains. Subtracting the [separate counts of persistent events](PROJECTION_JITTER.md) would answer a different question.

## Limits imposed by the choice of image

For each window and each joint selection of exposures, subtract the original event indicator from the older one. A difference of −1 denotes a loss, zero an unchanged outcome and +1 a gain. The common-offset calculation uses one timing offset over the entire panel. For the more conservative calculation, take the minimum and maximum signed change separately within each window, then sum those extrema. Each packet belongs to one disjoint window per recording and condition. Allowing selections to vary between repeated views gives bounds even if some errors would in practice be shared.

| Report displacement | Common offset, count | Offset per report, count | Offset per report, percentage points |
|---|---:|---:|---:|
| Unchanged | +13 to +20 | −23 to +51 | −0.21 to +0.46 |
| 25 m forward | −259 to −193 | −373 to −79 | −3.36 to −0.71 |
| 25 m behind | +173 to +204 | +37 to +349 | +0.33 to +3.15 |
| 25 m left | −20 to −13 | −51 to +23 | −0.46 to +0.21 |
| 25 m right | −20 to −13 | −51 to +23 | −0.46 to +0.21 |

For the forward case, 122 losses and ten gains occurred under every timing choice in their respective windows. Up to 383 losses and 43 gains were possible. The minimum net change is therefore 10 − 383 = −373. The maximum is 43 − 122 = −79. A lateral change or a control warning showed no comparable guarantee of direction when timing could vary by report.

Giving each contributing passage equal weight gave forward limits of −5.39 and −1.07 percentage points. After omitting one passage at a time, the upper limit closest to zero was −0.86 points. The rearward lower limit closest to zero was +0.37 points. Silhouette gave the same directions, with pooled bounds of −3.19 to −0.85 points forward and +0.43 to +2.64 points rearward. The two profiles share recordings and simulated motion.

These are deterministic limits for the specified image selections, displacements and archived trajectories. They do not measure sampling uncertainty or imply that age is identifiable from a single observation. The simulated age change affects the position itself. Retiming changes the comparison image. A real feed can have both effects as well as errors outside these bounds.

## Reproduction

The first two commands use the public tables. The last requires the original private archives, fresh destinations and a future UTC deadline.

```powershell
python -B -m unittest airwatch.test_projection_age_pairs airwatch.test_projection_jitter airwatch.test_projection_retiming
python -B -m airwatch.projection_age_figure Results/paired-age.pdf
python -B -m airwatch.projection_age_pairs_study Results/jitter.sqlite Results/retiming.sqlite Results/report-projection.sqlite Results/pixel-clock.sqlite Results/age-pairs.sqlite Results/projection_age_pairs.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

**Supplementary figure.** Change in warning fraction with 100 ms of additional target age, in percentage points of each tracker's eligible windows. The displacement rows count newly introduced warnings. The unshifted row counts control warnings. Points use the original image timing. Short orange intervals allow one common offset and blue intervals allow an offset for each report. These are sensitivity ranges.

The replay recovered the per-window results from both earlier [age conditions](PROJECTION_JITTER.md) and their [common-offset decisions](PROJECTION_RETIMING.md). A separate reconstruction using direct pinhole projection and Cartesian enumeration checked all 670,219 paired exposure selections in the five conditions, including missing outcomes, and reproduced the ten aggregate rows. The private archive records eligibility, choices, gains, losses and signed common-offset changes. A value of −2 denotes unavailable transitions. The public table expresses all rates over eligible windows and all omission limits over equally weighted passages.
