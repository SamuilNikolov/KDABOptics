# Compare intake spacing before and after a tracking gap

The [independent arrival replay](RELOCK_TRANSFER.md) tests this gate on a different contributor's recording and reviews every proposal.

A restart rule based only on three mutually consistent pairs followed the wrong features in [one real approach](RELOCK_TRIAL.md). Checking the previous scale retained all nine correct extra measurements and rejected the four bad ones on that same approach. **The choice was made after seeing the failure.** No automatic restart is enabled in the tower.

[Aggregate comparisons](metrics/pregap.csv) · [Guard implementation](../airwatch/pregap.py) · [Departure source and earlier review](INTAKE_SPACING.md)

## What the guard does

After a gap longer than a second, retain the three-candidate rule. Before releasing a new pair, divide the larger spacing by the smaller spacing using the candidate and the last released pair before the gap. Reject factors above the selected limit. Rejected proposals never move the reference. The reference resets only on an issued observation. The rule is causal and symmetric for growth and shrinkage. There is no compensation for zoom or aspect angle.

| Natural arrival | Outputs / 259 | Correct extra pairs | Wrong extra pairs | Restart events |
|---|---:|---:|---:|---:|
| Original restart | 127 | 9 | 4 | 2 |
| Factor 1.10 | 114 | 0 | 0 | 0 |
| Factor 1.25 | 123 | 9 | 0 | 1 |
| Factor 1.50 | 123 | 9 | 0 | 1 |
| Factor 2.00 | 127 | 9 | 4 | 2 |

The valid restart increased apparent separation from about 242 to 282 pixels. The next restart changed spacing from about 298 to 151 pixels. The tighter factor lost the valid release. A factor of two admitted both. The 737 departure produced no natural restart under any variant. The original three-candidate rule already withheld its six reviewed wrong pairs. There is no independent success against a second bad restart here.

## Withholding an additional 1.5 seconds

On both clips, hide the same 15 consecutive observations at presentation times from 15.0 to just before 16.5 seconds. Each clip produced a visually correct restart after the imposed loss under all tested factors. At 1.25 the arrival produced 106 outputs and the departure 164. Of the releases beyond a permanent timeout, **47 arrival and 137 departure observations were not individually inspected**. The aggregate table reports that gap. Only the 15 targeted arrival frames and seven targeted departure frames received manual identity labels. The two replays reuse those labels.

Scale can change with focal length, orientation or distance. A wrong feature can also have the right scale. Testing a frozen rule on new optics and views is necessary before generalizing. The measurements establish no physical distance or ADS-B error.

## Reproduce

Use the two local archives from [the approach](RELOCK_TRIAL.md#local-reproduction) and [the departure](INTAKE_SPACING.md#reproduce). Both clips are by PDX Aviation - HD(ish) Plane Spotting, CC BY 3.0. Keep the source media, marked images and per-frame records local.

```powershell
python -B -m airwatch.pregap Results/relock.sqlite Results/verdicts.csv Results/intakes.sqlite Results/departure.csv Results/pregap.sqlite Results/pregap.csv
python -B -m unittest airwatch.test_pregap
```

Use the arrival review as given and the same `frame,verdict` format for the departure. Inspect the six observations after the first natural gap over a second plus the first masked restart. Label both, wrong or uncertain. Keep all 240 departure samples including the calibration interval. Omit the arrival template from the 259 scored opportunities. The new archive links source and label digests to clip, scene, method and frame. Each row retains presentation time and elapsed time in seconds, spacing in pixels, scale factor, candidate streak, decision and optional review. The labels never enter the guard. The `rejected` count records individual failed scale checks. `extra` counts releases beyond the irreversible timeout. Review counts refer to the targeted subset, including marks outside that extra set.
