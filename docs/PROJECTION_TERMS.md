# Why did the unshifted report produce a warning?

**The simulated report error alone reached threshold in 507 of the 523 windows that warned with both the measured and the reference image point.** In the other 16, neither report error nor motion between measurement and exposure reached threshold alone. The two vectors together did. This comparison uses the Guarded optical tracks and shared age correction on the original nine simulated passages.

[Fixed analysis](PROJECTION_TERMS_PLAN.md) · [Aggregate results](metrics/projection_terms.csv) · [Signed components](../airwatch/projection_terms.py) · [Replay](../airwatch/projection_terms_study.py) · [Tests](../airwatch/test_projection_terms.py)

## Decomposition on the same observations

For each report let $a$ be the optical anchor, $b$ the projected simulator origin at the exposure, $c$ the projected origin at the actual measurement time, and $d$ the projected report with its simulated position error. All four points are in pixel coordinates. The unshifted residual is

$$
d-a = (b-a)+(c-b)+(d-c).
$$

The first term includes image localization and possible association errors. The second measures aircraft motion between the two times, including the effects of report age, its correction and exposure selection. The last measures the projection of the injected position noise at the measurement epoch. We subtracted that noise in three dimensions before projecting the reference position and checked it against the interpolated simulated trajectory. These diagnostics use simulation truth after optical inference.

We averaged each vector over exactly the reports included in the original four-receipt comparison and multiplied by 1,000 divided by the focal length in pixels. We then applied the same threshold of five to the norm of each sum. This preserves the original 11,102 usable and 4,738 unavailable windows. No intermediate measurement-epoch projection fell outside the field among included reports here.

| Included terms | Warned | Also warned in original | Original only | Subset only |
|---|---:|---:|---:|---:|
| Anchor | 190 | 189 | 567 | 1 |
| Motion | 0 | 0 | 756 | 0 |
| Report | 537 | 515 | 241 | 22 |
| Anchor and motion | 190 | 189 | 567 | 1 |
| Anchor and report | 738 | 729 | 27 | 9 |
| Motion and report | 557 | 523 | 233 | 34 |
| All three | 756 | 756 | 0 | 0 |

The final two rows reproduce the [reference-point substitution](PROJECTION_ANCHORS.md). Of all 756 original warnings, 515 crossed the threshold with the report term alone, 189 with the anchor term alone and 52 with no single term large enough. None crossed on two separate individual terms in this condition. The 507 above are the subset of 515 that also warned after the measured anchor was replaced.

Motion alone never reached threshold. Removing motion from the full score still eliminated 27 warnings and introduced nine. Removing report error eliminated 567 and introduced one. The reduction from removing the report term was 3.58 percentage points over all scheduled windows and 4.08 points with equal passage weights. All nine passages had fewer warnings. Omitting a passage gave decreases of 3.42–4.57 points. Omitting an aircraft seed gave decreases of 2.89–5.10 points. These ranges describe the particular panel.

## Large errors and frequent errors differ

The mean squared norms of the anchor, motion and report terms were 10.227, 0.065 and 6.491 in squared scaled image units. Their respective pairwise contributions, twice the mean dot product, were +0.026 for anchor with motion, −0.017 for anchor with report and −0.013 for motion with report. Adding the three squared terms and three cross terms gives 16.779 before rounding. The largest mean square belonged to the anchor term, even though report error crossed threshold more often. A few large residuals can have a disproportionate effect on the mean square.

These terms do not partition an unknown physical cause. Even a small net cross term can conceal both reinforcement and cancellation on individual windows. With receipt time alone, 499 of 1,189 original warnings had no single term at threshold. That timing assumption also changed the selected exposures and yielded 11,112 usable windows. A comparison of the two totals alone would mix timing with changed support.

The [axis comparison](PROJECTION_AXES.md) separates horizontal and vertical image responses. With the projected report term alone, 415 of 537 norm warnings met the vertical cutoff and 27 met the horizontal cutoff, including seven that met both.

## Reproduction and data definitions

The first command verifies the public summaries. Replaying requires the private archives, compatible source versions, new outputs and a future UTC deadline.

```powershell
python -B -m unittest airwatch.test_projection_terms
python -B -m airwatch.projection_terms_study Results/anchors.sqlite Results/pixel-clock.sqlite Results/report-projection.sqlite Results/vectors.sqlite Results/terms.sqlite Results/projection_terms.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The CSV contains all eight subsets for each profile and clock. The warning columns apply the threshold to the vector sum for that row. The pattern columns instead indicate exactly which terms reached threshold when scored separately. The empty pattern therefore counts original warnings that no single term would have produced. The common pattern column additionally requires a warning with the reference anchor. Rate differences are subset minus original in percentage points. The omission columns use equal passage weights. Outside counts refer to individual contributing packets, with a second count restricted to usable windows.

The private archive preserves three signed terms per window, exposure slots, measurement epochs, original packet masks, intermediate visibility and links to the original histories. A separate calculation used archived camera axes, interpolated positions and measured image points directly. It verified 126,720 scheduled windows across the two profiles and four clocks and reproduced all 64 aggregate rows. The largest difference in a signed component was below $10^{-12}$ scaled units.
