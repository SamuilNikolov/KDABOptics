# Can an earlier motion check recover missed shifts?

[Follow-up calibration against severe age onset and recovery](MOTION_STRESS.md)

**Relaxing the motion threshold alone produced more candidates but no more correct detections under shared delay.** With the original first-response policy, lowering the standardized threshold from 4.4 to 2.8 increased shifted candidates from 1,140 to 1,252. The same 659 paired successes survived the calibrated screen. Changing the contrast check and allowing repeated decisions increased that count to 724, mostly for backward shifts. Severe hidden age still defeated the timing test.

[Gate diagnosis](COHERENCE_LOSSES.md) · [Candidate replay](../airwatch/motion_pool.py) · [Comparison](../airwatch/motion_screen.py) · [Aggregate CSV](metrics/pulse/motion_screen.csv)

## Design

Use only prior exploratory timing batches. The first 72 batches (180–251) calibrate and the next 180 (252–431) evaluate. Each batch contains the same ten views and a matched control and two shifted arms for each profile. These are reused clips and timing draws from a previous exploratory study. No confirmation data enter this comparison. The original study and its frozen decision rules are unchanged.

At each delivered update, collect only checks that pass the same camera trajectory, sign coherence and optical level conditions. The original gate requires a standardized motion change at least 4.4, a second estimate with the same step direction from the same report history, and a contrast advantage above 4. Alternatives lower the standardized threshold to 3.4 or 2.8. The relaxed contrast variant keeps the 2.8 requirement while removing the separate contrast advantage and sign check. Existing abruptness and magnitude checks still apply. All observations are frozen before using simulation outcomes to evaluate them.

Compare two policies using estimated absolute displacement divided by measured speed.

- **First** evaluates the first camera-supported candidate and stops even if its score is too low.
- **Repeat** evaluates until the first score above the threshold or the episode ends. It never selects an event by looking for a future maximum.

Calibrate each rule separately on the maximum score that could cause a release during an unshifted episode. Use the stricter cutoff across API-only, shared delay and ordinary hidden-age cases, allowing at most seven releases in each group of 720 controls. A tie abstains. Stress conditions for age clearance and severe age do not set the threshold. Cutoffs were about 0.735 s for First and 0.737 s for Repeat. All 37,800 replayed histories matched the original first-candidate summaries in the eight fields checked.

## Results

Each row has 1,800 controls and 1,800 shifts per sign. The final columns aggregate both signs out of 3,600. Success requires a correctly signed response with a verified link after onset and no alert on its matched control. The five-second column additionally restricts release latency. The accuracy column separately requires at most 5 m error. All missing and screened events remain in the denominators.

| Condition | Gate and policy | False | Forward | Backward | By 5 s | Within 5 m |
|---|---|---:|---:|---:|---:|---:|
| Shared delay | Reference first | 11 | 179 | 480 | 472 | 159 |
| | Reference repeat | 9 | 181 | 500 | 476 | 161 |
| | 2.8 first | 11 | 179 | 480 | 472 | 159 |
| | Relaxed first | 12 | 179 | 518 | 511 | 165 |
| | Relaxed repeat | 10 | 181 | 543 | 521 | 171 |
| API only | Reference first | 0 | 328 | 317 | 492 | 490 |
| | Relaxed repeat | 0 | 338 | 324 | 506 | 498 |
| Hidden age | Reference first | 13 | 203 | 395 | 406 | 214 |
| | Relaxed repeat | 14 | 206 | 433 | 432 | 226 |
| Age clears | Reference first | 12 | 393 | 204 | 407 | 217 |
| | Relaxed repeat | 12 | 427 | 210 | 440 | 233 |
| Severe hidden age | Reference first | 1,132 | 5 | 54 | 39 | 4 |
| | Relaxed repeat | 1,151 | 5 | 53 | 38 | 4 |

Under shared delay, relaxed repeated checks gained 64 backward successes and lost one, a net gain of 3.50 ± 0.25 percentage points. Forward success changed by +0.11 ± 0.07 points. The false-control difference was −0.06 ± 0.10 points. These are paired standard errors over ten blocks, conditional on the calibration and the fixed views. The apparent reduction by one false response is inconclusive. For shifts of 10–25 m, the combined success count increased from 185 to 239 out of 2,400.

The severe-age case added 19 false controls without improving accuracy. This rules out recommending relaxed repetition as a general fix for timing uncertainty. The additional successful cases under moderate delay justify studying a separate age-sensitive screen before changing any default.

## Reproduce

Use the local caches described in the [main study](COHERENCE.md) and fresh output paths. The intermediate archive contains research events and stays local.

```powershell
$r = 'Results/Recognition/weather'
$until = [DateTimeOffset]::UtcNow.AddMinutes(45).ToString('o')
python -B -m airwatch.motion_pool "$r/screen" "$r/Cadence836" Results/pool.npz --until $until
python -B -m airwatch.motion_screen Results/pool.npz Results/screen.csv
python -B -m unittest airwatch.test_motion_screen
```
