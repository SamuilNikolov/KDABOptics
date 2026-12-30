# Allow a different timing error for every report

**Of the 828 forward responses that persisted under a common timing offset, 826 persisted when each report could select its own offset within ±25 ms.** In one of the two remaining windows a choice of images produced a warning on the unchanged reports. In the other, the displaced score could fall below threshold. Both retained enough matched reports.

The difference was small in the nine simulated passages. More importantly, 733 of the 756 unshifted warnings also persisted under every choice. Persistence alone cannot distinguish a displaced report from a warning already present in the simulation.

[Plan](PROJECTION_JITTER_PLAN.md) · [Common offset results](PROJECTION_RETIMING.md) · [Aggregate data](metrics/projection_jitter.csv) · [Evaluation](../airwatch/projection_jitter.py) · [Independent check](../airwatch/projection_jitter_audit.py)

## What changes when the errors can differ?

Each row summarizes the same 15,840 scheduled Guarded windows under shared timing. The first row counts unshifted warnings. The remaining rows require a warning in the displaced stream and a quiet control on identical reports. A single time choice for each report applies to both streams. The camera track and simulated receipt times remain fixed.

| Report displacement | Original | Every common offset | Every per-report choice | At least one common offset | At least one per-report choice |
|---|---:|---:|---:|---:|---:|
| Unchanged | 756 | 735 | 733 | 774 | 775 |
| 25 m forward | 920 | 828 | 826 | 1,008 | 1,012 |
| 25 m behind | 809 | 739 | 738 | 880 | 884 |
| 25 m right | 10,346 | 10,320 | 10,319 | 10,378 | 10,380 |
| 25 m left | 10,346 | 10,320 | 10,319 | 10,378 | 10,380 |

The common-offset calculation left 180 forward windows sensitive to timing (1,008 minus 828). With report-specific choices, 186 were sensitive (1,012 minus 826). Two previously persistent events became sensitive, and four previously absent events became possible. These six windows came from five separate simulated passages.

Of all scheduled windows, 5.21% produced a new forward warning for every timing choice. With equal weight per passage, this fraction was 6.29%, ranging from 4.79% to 7.07% after omitting one passage at a time. The 826 persistent windows made up 89.8% of the original 920 new warnings. This latter percentage is conditional on the original outcome and cannot serve as a detection rate for a 25 m discrepancy.

With 100 ms of additional hidden age the corresponding count was 633 of 698. For Silhouette, the counts were 710 of 791 at the original age and 515 of 578 with hidden age. These are separate totals for each age. Their difference does not identify which windows changed.

## Enumeration and checks

Each of the four reports has up to three distinct exposure choices in these recordings. The [13-point construction](PROJECTION_RETIMING_PLAN.md#sampling-the-entire-interval) supplies them all. A missing observation is a choice whenever it occurs. For every combination the calculation uses signed two-dimensional residuals, the original aperture and report masks, and a minimum of two usable pairs. It averages the residual vectors before testing their norm. A report that could select two different exposures may contribute differently to the mean under each choice.

Across 55 recordings, two profiles, two age conditions and 288 windows per recording there were 63,360 scheduled windows before counting displacement conditions. The [replay](../airwatch/projection_jitter_study.py) evaluated 1,340,438 distinct selections across these windows and scored each selection under five conditions. These selections have no implied probability and add no independent observations.

1. Recovered all 13 common-offset masks and residuals from the expanded choices and checked all warning decisions.
2. Independently reconstructed the full set of selections from the frozen optical observations, packet states and camera parameters. A second implementation assigned each exposure to the ticks it could cover, projected coordinates by direct pinhole division, and enumerated the Cartesian products. Every selection count, matched count and event count agreed for every window and arm.
3. Confirmed that the new intersection lies inside the common-offset intersection and the new union contains the common-offset union. The CSV breaks down losses in order of failed support, a newly warning control, then a quiet displaced score. A missing comparison cannot produce a warning. The support columns count windows retaining matched reports at every choice. They do not require identical report membership across choices.

The timing perturbation changes which image the system consults. It does not change the simulated report coordinates or introduce new physical motion. These results depend on the 30 Hz recording schedule, track lock, error model and fixed threshold. The choice sets would need to be constructed from measured exposure intervals on a real device.

## Reproduction

The first command exercises hand-scored cases and the published tables. The next two require the private archives. Use fresh destinations and a future UTC deadline.

```powershell
python -B -m unittest airwatch.test_projection_jitter airwatch.test_projection_retiming
python -B -m airwatch.projection_jitter_study Results/retiming.sqlite Results/report-projection.sqlite Results/pixel-clock.sqlite Results/jitter.sqlite Results/projection_jitter.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m airwatch.projection_jitter_audit Results/report-projection.sqlite Results/pixel-clock.sqlite Results/jitter.sqlite --until YYYY-MM-DDTHH:MM:SS+00:00
```
