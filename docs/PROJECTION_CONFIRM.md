# A second warning reduced unshifted responses and delayed detection

**Requiring warnings one second apart reduced unshifted alerts from 427 to 214 by eight seconds. Responses to a 25 m forward step fell from 636 to 410. For the same step to the right, the count fell from 3,439 to 3,399.** These are matched comparisons on the same simulated histories. The smaller change for the rightward step at eight seconds conceals a larger loss at four seconds.

[Fixed comparison](PROJECTION_CONFIRM_PLAN.md) · [Aggregate data](metrics/projection_confirm.csv) · [Rules](../airwatch/projection_confirm.py) · [Replay](../airwatch/projection_confirm_study.py) · [Figure](../airwatch/projection_confirm_figure.py) · [Tests](../airwatch/test_projection_confirm.py)

## What counted as confirmation

We kept the [original optical tracks](PROJECTION_ONSET.md), the threshold of five and the same 1 Hz reports. Each warning uses a four-receipt mean with at least two valid pairs including the newest. The opening comparison establishes eligibility. After the opening, we tested three rules.

* **One warning.** The first qualifying warning triggers a response.
* **One second apart.** Two adjacent scheduled decisions must both warn. A quiet or unavailable decision breaks the sequence.
* **Four seconds apart.** Two decisions four seconds apart must both warn. Their windows share no reports. The intervening decisions do not enter this rule. The earliest response is at five seconds.

For a pair, the second receipt determines the response time. Only the first response under each rule can earn credit. An incremental response requires the matched control to have stayed free of a response under that same rule through the decision. Report membership must agree at both constituent windows. A single warning in the control need not preclude incremental credit under a two-warning rule.

## Guarded with shared timing

We scheduled 5,280 histories per condition. There were 1,512 missing and 245 already warning baselines, leaving 3,523 quiet starts. The table counts raw first responses for unchanged reports and incremental first responses for displaced reports. Entries give cumulative counts at four and eight seconds.

| Condition | One warning | One second apart | Four seconds apart |
|---|---:|---:|---:|
| Unchanged | 187 / 427 | 65 / 214 | 0 / 41 |
| 25 m forward step | 268 / 636 | 104 / 410 | 0 / 185 |
| 25 m rightward step | 3,375 / 3,439 | 2,631 / 3,399 | 0 / 3,119 |

At four seconds, 3,497 quiet starts had at least one supported decision. Only 3,198 had an opportunity to confirm on adjacent decisions. No history could yet meet the four-second separation requirement. At eight seconds the corresponding opportunity counts were 3,521, 3,500 and 3,339.

By eight seconds the proportion of quiet starts with an unshifted response fell from 12.12% to 6.07% with adjacent confirmation. It fell further to 1.16% for disjoint windows. Adjacent confirmations often repeated most of the same evidence. Of the 214 first unshifted pairs, 122 shared three reports, 83 shared two and nine shared one. Even disjoint windows retain dependence through correlated position errors and a common optical track.

## Paired decisions at eight seconds

| Adjacent confirmation vs. one warning | Both | Single only | Pair only | Median additional time if both |
|---|---:|---:|---:|---:|
| Unchanged | 214 | 213 | 0 | 1 s |
| Forward step | 376 | 260 | 34 | 1 s |
| Rightward step | 3,369 | 70 | 30 | 1 s |

In the forward case, 559 histories triggered a raw adjacent response. An earlier or coincident adjacent response in the control prevented credit in 149. In 34 histories the pair earned incremental credit that the single warning did not earn. The timing comparison includes only the 376 histories that earned credit under both rules. Of those, 334 required one additional second. Cases that never responded have no measured delay.

The eight-second unshifted and forward counts fell on each of the nine underlying passages. With equal passage weights the decreases amounted to 4.43 and 4.66 percentage points of scheduled histories. Omitting each passage gave reductions of 3.82–4.91 and 4.02–5.20 points. The rightward effect varied more in direction. Three passages gained incremental responses, two tied and four lost responses. Its equal-passage change was −0.38 points, with a range of −1.06 to +0.21 points after omitting one aircraft seed at a time.

The rightward ramp illustrates the effect of the eight-second observation limit. With a six-second rise to 25 m, incremental responses numbered 3,234 for one warning, 2,951 for adjacent decisions and 1,027 for disjoint windows. Nothing in this replay establishes which histories would have responded after observation ended.

## Interpretation and checks

These are simulated receipt times. They exclude camera delivery and processing. The results describe responses to copied reports and do not establish the operating point for a field deployment. The main manuscript retains the single warning as the primary endpoint.

The aggregate table labels the gap between the two decisions in seconds. Zero denotes the single-warning rule. The opportunity counts require a quiet start. The overlap columns count shared packets for raw first pairs, including those without incremental credit. The delay columns count extra seconds for histories meeting the indicated endpoint under both rules. Cumulative counts after a row's horizon are left blank. Rate differences are confirmation minus single warning. Omission ranges use equal passage weights.

A chronological scan of the scores and masks in the original onset archive verified all 1,140,480 rule outcomes and reproduced every field in the 432 aggregate rows. The private archive retains the source links, first raw response, last supported opportunity, outcome, overlapping report count and an eight-bit opportunity mask. The least significant bit corresponds to one second. A shared count of −1 means no pair. A first or last time of zero means that the respective event did not occur.

```powershell
python -B -m unittest airwatch.test_projection_confirm
python -B -m airwatch.projection_confirm_figure Results/confirmation.pdf
python -B -m airwatch.projection_confirm_study Results/projection-onset.sqlite Results/confirm.sqlite Results/projection_confirm.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The test uses the public onset and confirmation tables. The figure requires Matplotlib. The last command requires the original private onset archive and fresh local paths.
