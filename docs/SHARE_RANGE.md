# Can the forward sensitivity be recovered?

**Only under stronger timing assumptions in this trial.** With a 500 ms primary delay and half of that delay also missing from the second clock, knowing only an upper bound of 50% allowed 127 forward +25 m confirmations. Knowing the share lay between 45% and 55% allowed 888. Knowing the exact 50% share allowed 1,150. However, applying the exact-share model to independent timestamps created 665 false directions at zero displacement, with no clock conflicts.

[All tests](metrics/share_range.csv) · [Feasible range](../airwatch/share_range.py) · [Replay](../airwatch/share_study.py) · [Upper bounds](AGE_ENVELOPE.md)

## Accuracy depends on external evidence

Each result covers 3,840 simulated histories. The delay is sustained and the actual share is 50%. Counts include missing optical tracks and report loss. A false direction at +15 m crosses the 20 m decision boundary.

| Assumed share | Correct +25 m at 500 ms | Correct −25 m at 500 ms | False +15 m at 500 ms | Correct +25 m at 1.5 s |
|---|---:|---:|---:|---:|
| 0–100% | 127 | 0 | 0 | 0 |
| 0–50% | 127 | 959 | 0 | 0 |
| 40–60% | 689 | 121 | 2 | 28 |
| 45–55% | 888 | 424 | 10 | 272 |
| 50% | 1,150 | 959 | 37 | 1,078 |

Holding the share at 50% while changing the amount of hidden delay also exposed a difference. At 500 ms peak, replacing the 0–50% bound with a known 50% share raised +25 m detections from 1,189 to 1,722 on intermittent delays and from 867 to 1,289 on a ramp. The ramp changes age over seven reports. The displacement is still a step.

Changing the actual share can make these improvements disappear. With a steady 500 ms primary delay and a 50% assumption, enabling 50% sharing after three independent readings produced 355 false directions at zero shift. Disabling sharing at that point produced 376. Neither switch caused a clock conflict. Assuming 50% under full sharing at 1.5 s reversed 1,949 forward +25 m shifts. Even at the correct fraction, residual optical and timing uncertainty remains.

**Field implication.** Keep the shared fraction unknown until independent measurements characterize the receiver and the upstream timestamp path. Estimating it from an apparent optical discrepancy and then scoring that same discrepancy would be circular. The experiment supplies the assumed range externally and tests every rule against every condition. No live estimator was changed.

## How the lower limit works

Use the [previous timing model](AGE_ENVELOPE.md#construction). If the minimum possible shared fraction is `L`, the auxiliary noise-free age cannot exceed `(1 − L)A + L*p1` for actual age `A`. Add `(q0 − L*p1)/(1 − L)` to the lower-bound maximum, keeping both `p0` and `q0`. The upper endpoint uses the largest permitted fraction. Reject an empty intersection and add the camera uncertainty only once. The estimator inputs are the two readings and the chosen range. No hidden-age or displacement truth enters that calculation.

```powershell
python -B -m airwatch.share_study Results/freshness-cases.sqlite Results/envelope.sqlite Results/share-range.sqlite Results/share_range.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_share_range
```

The local v1 study retains 24 auxiliary schedules, 144 timing windows and 2,160 action arrays. Its 360 overlapping controls must reproduce their parent votes exactly. Use the [same array layout](AGE_ENVELOPE.md#reproduction). The timings table adds the observed auxiliary seconds. The join and release conditions change the fraction at the fourth scored opportunity. The donor noise, tag loss and measured detector delays are unchanged. The CSV pairs each rule against the unrestricted 0–100% range on that fault. Contradictions are missing votes under the original two-in-three rule. They do not erase past votes. Age diagnostics count shared received tags once per schedule.
