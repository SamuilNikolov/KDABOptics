# How well does the calibrated threshold transfer?

**On identical evaluation reports, fitting the cutoff with independent errors increased the unshifted warning fraction from 5.20% to 11.96%.** This comparison used the original correlation of 0.59049 for evaluation. The number of new 25 m forward warnings rose from 773 to 1,431. It would be misleading to quote that increase without the change in unshifted warnings.

[Plan](PROJECTION_CORRELATION_TRANSFER_PLAN.md) · [Results](metrics/projection_correlation_transfer.csv) · [Calculation](../airwatch/projection_correlation_transfer.py) · [Replay](../airwatch/projection_correlation_transfer_study.py) · [Tests](../airwatch/test_projection_correlation_transfer.py)

## What was fitted?

We applied the [earlier calibration procedure](PROJECTION_AXIS_CUTOFF.md) to the norm of the mean image residual on the [matched error sequences](PROJECTION_CORRELATION.md). For each aircraft seed we withheld every recording of that seed, sorted the usable control scores from the other four seeds, and selected one-based rank 1 + ceil(0.95 × (n − 1)). Scores at or above the selected value warned. We made no use of displaced reports in calibration. Each optical profile was fitted separately. All rows use the shared delay estimate.

Training and evaluation here refer to fitting and assessing a score cutoff. The optical tracker remained fixed. [The detector development data](TRAINING_PHASE.md) include all nine passages. The same 96 report histories recur over camera and weather settings. Held aircraft folds do not give independent detector validation.

## Guarded control warnings

The table gives the fraction of 11,102 usable control windows that warned. The 4,738 unavailable windows remain in the schedule. Each column holds the evaluation images, packets and scores fixed. Each row applies a common set of five fitted cutoffs.

| Correlation in calibration | Cutoff range | Evaluate at 0 | Evaluate at 0.59049 | Evaluate at 0.9 |
|---|---:|---:|---:|---:|
| 0 | 3.75–5.20 | 609 (5.49%) | 1,328 (11.96%) | 1,947 (17.54%) |
| 0.59049 | 5.20–7.11 | 263 (2.37%) | 577 (5.20%) | 960 (8.65%) |
| 0.9 | 5.81–8.41 | 230 (2.07%) | 419 (3.77%) | 653 (5.88%) |

With the original evaluation errors, the independent calibration introduced 751 unshifted warnings and cleared none. The fraction warned ranged from 1.03% to 30.68% across the five held aircraft folds. The fraction also increased when counted once per complete 12-receipt replay, from 332 of 3,445 to 833 of 3,445. Changing the calibration to 0.9 instead cleared 158 windows and left 200 complete replays with a warning.

With independent calibration, eight of nine passages had more unshifted warnings and one tied. Giving passages equal weight, the increase was 5.57 percentage points of scheduled windows. Omitting one passage gave 4.76–6.27 points. Omitting one aircraft seed gave 3.95–6.88 points. These ranges leave the fitted thresholds unchanged. They describe the mix of evaluation cases.

## What counts as a new warning?

On the original evaluation reports, a 25 m forward change triggered 1,431 new warnings with the independent calibration and 773 with the original calibration. The gain of 1,044 and loss of 386 have different explanations.

* **Displaced scores.** Among 9,774 windows with quiet controls under both calibrations, the independent calibration gave 1,431 forward responses and the original gave 387. All 387 also responded under the independent calibration.
* **Control eligibility.** The independent calibration already warned on 386 other controls whose displaced scores gave new warnings with the original calibration. These cases no longer counted as new.

At 25 m rightward, the independent calibration gained 232 new warnings but lost 751 to changed control eligibility. Its 9,774 new warnings were fewer than the original 10,293, even though its raw displaced warning count was larger.

## When calibration and evaluation have the same correlation

The following three comparisons use different simulated report coordinates. The last three columns use the **same 10,096 windows** where all three corresponding controls were quiet. The first count uses each condition's own quiet controls.

| Correlation | New forward, own controls | Forward, common | Behind, common | Right, common |
|---|---:|---:|---:|---:|
| 0 | 1,449 | 1,246 | 974 | 10,096 |
| 0.59049 | 773 | 596 | 483 | 9,864 |
| 0.9 | 642 | 523 | 469 | 8,780 |

With the fixed threshold of five, the forward count increased from 750 to 1,030 between the independent and 0.9 cases. After separate calibration it decreased from 1,449 to 642. Matching the calibration model changed the ordering. The held control percentages still differ, so the comparison does not fix a common false-alarm probability.

A rooftop study needs independent evidence on the temporal errors in each feed. Successive reported positions also reflect motion. Their raw correlation cannot establish the correlation of position errors. The three simulated values are sensitivity cases.

## Reproduction

```powershell
python -B -m unittest airwatch.test_projection_correlation_transfer
python -B -m airwatch.projection_correlation_transfer_study Results/correlation.sqlite Results/axis-cutoff.sqlite Results/transfer.sqlite Results/projection_correlation_transfer.csv --until YYYY-MM-DDTHH:MM:SS+00:00
```

The two inputs are the private coupled-report and earlier calibration archives. Use fresh destinations. The replay verifies identical packet masks, the original training contributors and thresholds, and all original shared-timing norm decisions. It preserves fitted values, ordered controls through the parent scores, fold membership, missing observations and individual calls locally.

The `event` field counts control warnings on unshifted rows and new warnings on displaced rows. The comparison for each transfer uses the same evaluation reports with thresholds fitted at that evaluation correlation. Fields ending in `_both` and `_eligibility` separate common quiet controls from changes in eligibility. The `common_` columns require a quiet control across three thresholds on one evaluation model. The `diagonal_` columns require a quiet control in all three evaluations with matching calibration. Encounter events require three available windows and, for displacement, a quiet control throughout.

Independent checks used sorted squared scores with exact integer ranks and chronological three-bit warning codes. They verified all 30 fold fits, 1,425,600 individual decisions including missing entries and 4,140 fields across 90 aggregate rows.
