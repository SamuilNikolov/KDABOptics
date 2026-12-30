# How long did it take to see the forward displacement?

**Four seconds after a 25 m forward step, the oblique view produced an incremental warning in 693 of 960 histories (72.2%). The near-axis view did so in 58 (6.0%).** The oblique count fell to 475 (49.5%) with an additional 100 ms of unrecognized report age. In both timing conditions the median time among oblique histories with an incremental warning was three seconds. Reporting that median alone would miss the loss of responses.

These are analytical projections with exact image points. They isolate geometry and report timing on [ten designed paths](VIEW_PANEL_PLAN.md). All ten paths differ from the [nine passages with measured optical tracks](PROJECTION_ONSET.md). No detector, image acquisition delay or real aircraft observation enters this calculation.

[Analysis plan](VIEW_ONSET_PLAN.md) · [Cumulative counts](metrics/view_onset.csv) · [Paired view effects](metrics/view_onset_contrast.csv) · [Paired age effects](metrics/view_onset_lag.csv) · [Calculation](../airwatch/view_onset.py) · [Figure](../airwatch/view_onset_figure.py) · [Tests](../airwatch/test_view_onset.py)

## What the camera comparison counts

The [constant-shift calculation](VIEW_GEOMETRY.md) scores three disjoint windows per history. Here the first four receipts define an unchanged baseline. The report displacement begins at 6 s, either immediately or as a linear ramp reaching 25 m at 12 s. We evaluate the displacement at the time represented by each report. Nominal correction allows for 500 ms of age and leaves the ±50 ms jitter unobserved. A further 100 ms of age moves the measurement earlier. For a ramp it also reduces the displacement applied during the rise.

At each of eight subsequent one-second decisions, at least two of the latest four scheduled reports must be usable, including the newest. A first warning requires an initially quiet baseline. It is **incremental** if no warning has occurred in the corresponding unshifted control through that decision and both calculations use identical packets at the decision. A later warning cannot replace a first warning. The control is available for paired evaluation only.

All 960 histories per view remain in the denominator. The 96 error and loss schedules per path are paired across views. Each camera is evaluated independently.

| Shift to 25 m | Near by 4 s | Oblique by 4 s | Near by 8 s | Oblique by 8 s |
|---|---:|---:|---:|---:|
| Forward step | 58 | 693 | 112 | 809 |
| Forward ramp | 15 | 110 | 66 | 619 |
| Rightward step | 887 | 832 | 905 | 900 |
| Rightward ramp | 286 | 169 | 875 | 774 |

For the forward step at four seconds, 636 histories responded only obliquely, one only near the flight axis and 57 in both views. The difference of 66.15 percentage points favored the oblique view on all ten paths. It ranged from 63.54 to 68.52 points when dropping one path and from 61.46 to 71.22 when dropping one aircraft type. These are sensitivity ranges for this design. Restriction to 920 histories with a quiet baseline in both views gave 692 and 58 incremental responses, respectively.

The rightward comparison illustrates the importance of the decision time. At four seconds the near-axis view yielded 55 more responses to the step. At eight seconds that difference was five.

## Unchanged reports and missing observations

Fifteen histories in each view lacked baseline support. A further 21 already warned near the axis and 23 obliquely. Of the 924 and 922 quiet starts, respectively, unshifted reports triggered 81 and 87 warnings over eight seconds. Only 775 and 773 of those starts had support at the final decision. Earlier alerts still count.

In the oblique view, the forward step produced 712 raw first warnings by four seconds and 830 by eight. Of these, 19 and 21, respectively, had an earlier or coincident control warning. No changes in packet membership excluded a first warning here. An unshifted warning remains possible with an exact camera because the reports contain position and timing errors.

## Timing sensitivity

In the oblique view the extra 100 ms removed 222 four-second responses to the forward step and added four. Every path produced fewer. Restricting the comparison to 903 histories with quiet oblique baselines under both clocks reduced the count from 678 to 473. The change in baseline eligibility therefore explains only part of the difference.

By eight seconds the oblique view gave 809 forward step responses at nominal age and 557 with hidden age. The corresponding ramp counts were 619 and 403. When receipt time was used directly, 912 oblique histories already warned before the shift and only 33 had a quiet baseline. Two histories yielded an incremental warning for the forward step by eight seconds.

The comparison measures simulated time from onset to receipt. The change is injected directly into a copied position report. Neither the timing nor the response establishes a cause for any field discrepancy.

## Reproduction and checks

The public calculation uses Python and NumPy. The optional figure uses Matplotlib. The last command requires a fresh directory under the ignored Results tree.

```powershell
python -B -m airwatch.view_onset
python -B -m unittest airwatch.test_view_onset airwatch.test_projection_onset
python -B -m airwatch.view_onset_figure Results/view-onset.pdf
python -B -m airwatch.view_onset --write Results/OnsetChecks
```

The local archive stores scores and inclusion masks in order of clock, path, view, treatment, history and decision. The baseline has index zero. A missing score is NaN. A first time of zero means no qualifying raw warning, and a last time of zero means no supported follow-up. Trigger displacement is signed in metres and missing when there is no raw warning. The archive retains measurement epochs, loss masks, signed offsets, seeds, path parameters and code hashes. In the aggregate tables the balanced columns are fractions. Each path has 96 histories, so the balanced and pooled fractions coincide.

An independent check used frozen absolute coordinates, the testbed camera model and a direct chronological scan of the rolling windows. It verified all 777,600 checks and 86,400 history outcomes across the five settings, including missing scores, mask membership, first and last times and displacement at the trigger. Absolute score differences were below $10^{-10}$. A separate recount reproduced all 202 aggregate rows.
