# Subtracting the opening residual changed which histories warned

**Both scoring rules gave 268 incremental warnings by four seconds after a 25 m forward step. They agreed on only 112 of those histories.** Subtracting the opening residual removed 156 responses and introduced 156 others. By eight seconds it yielded 53 additional forward responses, while warnings on unchanged reports increased by 264. We retained the original score for the primary comparison.

[Analysis plan](PROJECTION_CHANGE_PLAN.md) · [Paired counts](metrics/projection_change.csv) · [Calculation](../airwatch/projection_change.py) · [Archive replay](../airwatch/projection_change_study.py) · [Tests](../airwatch/test_projection_change.py)

## What changes with the scoring rule

A fixed error in camera pointing can introduce a nearly constant image offset. We tested the simpler case of a [constant translation](PROJECTION_DIRECTION.md). Let $r_t$ be the signed two-component mean of projected report minus measured anchor for four scheduled receipts ending $t$ seconds after the displacement began. As in the [original experiment](PROJECTION_ONSET.md), multiply each mean by 1,000 divided by the focal length in pixels. The two follow-up scores are

$$
S_t=\lVert r_t\rVert_2, \qquad D_t=\lVert r_t-r_0\rVert_2.
$$

Both use the same fixed threshold of five and require a usable, quiet opening window under $S_0$. An offset added to both vectors cancels in $D_t$. It can still change eligibility through $S_0$. The opening measurement error enters every difference, and the first three follow-up windows can share reports with the opening window. A discrepancy already present in the baseline can cancel as well.

We reused independent camera detections on the same 55 rendered recordings with simulated 1 Hz reports. We held the opening selection, packet masks and timing fixed across rules. Each rule has its own unchanged control. A first warning after displacement counts as incremental only if the corresponding control has stayed quiet through the decision and the same reports contributed. Control rows count raw first warnings.

## Guarded, shared correction for age

Each row retains 5,280 histories. Of these, 1,512 lacked a usable baseline and 245 already warned. The same 3,523 qualified for both rules. The two columns labeled “only” count histories that responded to just one rule by the specified time.

| Condition | By | Original | Difference from opening | Both | Original only | Difference only |
|---|---:|---:|---:|---:|---:|---:|
| Unchanged | 4 s | 187 | 205 | 89 | 98 | 116 |
| Unchanged | 8 s | 427 | 691 | 302 | 125 | 389 |
| 25 m forward step | 4 s | 268 | 268 | 112 | 156 | 156 |
| 25 m forward step | 8 s | 636 | 689 | 383 | 253 | 306 |
| 25 m forward ramp | 4 s | 56 | 47 | 12 | 44 | 35 |
| 25 m forward ramp | 8 s | 415 | 451 | 221 | 194 | 230 |
| 25 m rightward step | 4 s | 3,375 | 3,428 | 3,346 | 29 | 82 |
| 25 m rightward step | 8 s | 3,439 | 3,482 | 3,422 | 17 | 60 |

For the primary four-second forward comparison, three passages gained responses, five lost responses and one tied. Giving the nine passages equal weight changed the difference from zero to −0.02 percentage points of scheduled histories. Omitting each passage gave −0.23 to +0.16 points. Omitting each aircraft seed gave −0.48 to +0.27 points.

At eight seconds the forward difference was +1.50 percentage points among quiet starts. The corresponding change in unshifted warnings was +7.49 points, from 12.12% to 19.61%. Each of the nine passages had more unshifted warnings. With equal passage weights, the increase was 5.36 points of scheduled histories, or 4.57–5.95 points after omitting one passage. These ranges describe sensitivity to the recorded panel.

The clock matters. When we compared each report at receipt time without correcting its age, differencing increased forward step responses by eight seconds from 154 to 407 while unshifted warnings fell from 695 to 690. With the extra 100 ms of age and the shared correction, forward responses increased from 490 to 624 and unshifted warnings rose from 436 to 696. Each clock defines its own opening eligibility. The results do not isolate the effect of age across identical quiet starts.

## Reproduction and limits

The table repeats the full time series on each of the two horizon rows. The fixed and change prefixes identify the two rules. The final paired counts and differences apply only to the indicated horizon. All rate differences use change minus fixed. The quiet-start difference uses only initially quiet histories. Equal weights and omission ranges use all scheduled histories within each passage. The original source reports are simulated and the detector development set uses these same motions. The unshifted counts cannot establish a field false-alarm rate.

The private archive contains signed means, inclusion masks, image exclusions, paired scores, first raw warning and trigger displacement, first and last supported follow-up, and outcomes for both rules. A time of zero means no qualifying decision of that kind. A missing baseline makes the difference undefined throughout. Source links retain the original tracks, clocks, errors and seeds. A separate calculation using the archived camera axes, packet positions and image points checked all 760,320 history outcomes. The largest absolute difference in a signed component was below $10^{-12}$. We verified translation cancellation with an offset of $(0.6,-0.8)$ scaled units and independently reproduced every aggregate field.

```powershell
python -B -m unittest airwatch.test_projection_change
python -B -m airwatch.projection_change_study Results/projection-onset.sqlite Results/report-projection.sqlite Results/pixel-clock.sqlite Results/change.sqlite Results/projection_change.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The test uses the public counts. The replay requires compatible private archives and new output paths. No deployed alert rule changed.
