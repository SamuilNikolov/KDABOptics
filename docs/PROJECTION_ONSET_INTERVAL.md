# A warning can meet the deadline even when its first receipt changes

**A +25 m forward step produced 268 new responses by four seconds at the nominal alignment. Of these, 197 met the deadline throughout the wider timing interval. The corresponding rightward counts were 3,375 and 3,318.** Even among the 3,318 rightward responses that persisted, the first warning moved by at least one receipt in 458 cases. The time of the first warning and the decision to warn by a deadline have different sensitivities.

[Plan fixed before replay](PROJECTION_ONSET_INTERVAL_PLAN.md) · [80 aggregate rows](metrics/projection_onset_interval.csv) · [Scoring](../airwatch/projection_onset_interval.py) · [Archive builder](../airwatch/projection_onset_interval_study.py) · [Tests](../airwatch/test_projection_onset_interval.py)

## First response on the 1 Hz schedule

We used the [original step and ramp replay](PROJECTION_ONSET.md), retaining all 5,280 histories for each condition. Each simulated change begins six seconds into the recording, just after the four-report baseline in measurement time. The step reaches +25 m immediately and the ramp reaches +25 m over six seconds. We varied the camera query time by one [common offset across all twelve receipts](PROJECTION_INTERVAL.md), including the baseline. Estimated report ages, injected positions, losses and optical tracks were held fixed within each condition. The wider interval extends the ±25 ms camera allowance to include up to 100 ms of additional report age.

For Guarded with shared timing, 3,523 histories had a usable, quiet opening window at zero offset. Across the wider interval 3,507 retained a quiet start, and 3,481 had a supported update by four seconds at every offset. Each rolling window requires at least two usable pairs, including the newest report after onset. A shift counts only when the first raw warning precedes any control warning and uses the same reports as the control at that receipt. The control row counts its own first warning. These are separate outcomes. Subtracting the control count from the shifted count would double-count the adjustment.

| Change | Raw by 4 s at zero | Events by 4 s at zero | Persistent by 4 s over ±25 ms | Persistent by 4 s over −125 to +25 ms | Possible by 4 s over −125 to +25 ms | Persistent by 8 s over −125 to +25 ms |
|---|---:|---:|---:|---:|---:|---:|
| Unchanged | 187 | 187 | 183 | 171 | 229 | 390 |
| Forward step | 407 | 268 | 229 | 197 | 391 | 529 |
| Rightward step | 3,442 | 3,375 | 3,363 | 3,318 | 3,408 | 3,410 |
| Forward ramp | 223 | 56 | 41 | 21 | 103 | 320 |
| Rightward ramp | 1,182 | 1,041 | 1,003 | 885 | 1,137 | 3,179 |

An event is persistent if it occurred by the deadline at every alignment and possible if it occurred at any alignment. Different histories can require different alignments. The 171 persistent responses in the unchanged stream show that timing stability alone does not establish a displacement.

A [separate offset for each report](PROJECTION_ONSET_JITTER.md) reduced the narrower ±25 ms counts from 229 to 228 for the forward step and from 3,363 to 3,361 for the rightward step. Each report kept one exposure across the overlapping windows.

## What changed when the alignment moved?

Of 71 forward step events lost at four seconds, seven had a baseline warning somewhere in the interval, 30 lacked a raw response by the deadline at some alignment and 34 had an earlier or simultaneous control warning. The categories are exclusive in the [specified priority order](PROJECTION_ONSET_INTERVAL_PLAN.md). Checking the endpoints and zero would have overstated persistence in two forward cases and missed two possible events.

Among the 197 persistent forward step events, 169 always warned at the same receipt. The earliest and latest warning times differed by one second for 25 histories and two seconds for three. For the rightward step, the difference was one second in 376 histories, two seconds in 79 and three seconds in 3. A small change in requested image time can change which rolling comparison first crosses the threshold. A one-second difference between replays does not imply a one-second clock error.

Giving the nine passages equal weight, the forward and rightward persistent four-second fractions were 4.53% and 56.10% of scheduled histories. Omitting one passage at a time gave 3.74–5.09% and 51.38–61.42%, respectively. Omitting one of the five aircraft seeds gave 2.90–5.77% and 45.51–62.78%. The 55 recorded views and 96 histories per recording repeat these development passages. These ranges describe sensitivity to the sample.

When positions were sampled 100 ms earlier without changing the estimated age, 173 of 203 nominal forward step events and 3,345 of 3,379 rightward events persisted by four seconds. The pool of quiet starts also changed. Neither simulation measures field performance. Report receipt time excludes camera delivery, inference and display delays. A rooftop study would need independent timing evidence to interpret these latencies.

## Reproduction and data fields

```powershell
python -B -m unittest airwatch.test_projection_onset_interval
python -B -m airwatch.projection_onset_interval_study Results/projection-interval.sqlite Results/pixel-clock.sqlite Results/report-projection.sqlite Results/projection-onset.sqlite Results/projection-onset-interval.sqlite Results/projection_onset_interval.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The builder needs the four private inputs, compatible source versions, new outputs and a future UTC cutoff. The archive retains packet masks, rolling decisions, first warning, first supported follow-up for quiet starts and last supported follow-up, with references to the exposure and report archives. Zero times indicate absence. The original decision codes at zero offset were verified along with all nine scores and masks. A separate reconstruction using seeded schedules, exposure selection and direct projection verified 35,164,800 rolling decisions including unsupported comparisons and all 4,720 aggregate fields.

The CSV suffixes `zero`, `all` and `any` apply to quiet baselines, quiet starts with follow-up by the deadline, raw warnings and qualifying events. The `span` columns count persistent events by the difference in seconds between earliest and latest first receipts. The `stable` and `lost` summaries use scheduled denominators throughout. The three-point check samples the interval endpoints and zero.
