# KDAB 1 Hz study · final results

**Camera motion helped most when the reported speed was consistently wrong.** On fresh timing draws with a persistent 1–3 m/s speed error, the cautious correction raised the share of shifts measured within 5 m from 6.33% to 12.39%. Always combining the estimates reached 16.30%. When a new API delay was the only imposed fault, the raw method did best.

**The main unresolved problem is hidden age.** When both timing paths shared a delay, 2,833 of 12,600 unshifted histories triggered an initial response. That is 22.48% of controls. None of the distance corrections fixes that error. Keep the existing default and use the rooftop pilot to measure clock quality and quiet-control behavior before treating any candidate as a reliable alert.

[Comparison plan](FORWARD_PLAN.md) · [Aggregate CSV](metrics/pulse/forward_final.csv) · [Audit one track](IMAGE_SESSION.md) · [Phone pilot](PHONE_PILOT.md) · [Virtual tower](TOWER.md)

![Proportion of shifts measured within five metres under a persistent speed error, new API delay and growing speed error](metrics/pulse/Forward.png)

## Confirmation results

The planned comparison uses the estimate available 3.5 simulated seconds after the first response. Each row includes 25,200 shifted histories and 12,600 matched controls. Successful estimates include **both** shift directions and count missed detections against the result. The last two columns show changes for cautious correction in percentage points with one paired standard error.

| Condition | Raw successes | Combined | Cautious | False controls | vs raw | vs combined |
|---|---:|---:|---:|---:|---:|---:|
| Persistent speed error | 1,596 | 4,107 | 3,123 | 31 | +6.06 ± 0.24 | −3.90 ± 0.19 |
| New API delay | 6,358 | 5,512 | 6,321 | 8 | −0.15 ± 0.03 | +3.21 ± 0.19 |
| Growing speed error | 4,685 | 5,036 | 4,843 | 18 | +0.63 ± 0.13 | −0.77 ± 0.23 |

The cautious rule recovered 1,527 additional successes under persistent speed error and 158 under growing error, at a cost of 37 under a new delay. Always combining gained 2,511 under persistent speed error but lost 846 under the new delay. The mix of these faults on a real feed is unknown.

### Absolute distance error among eligible responses

| Condition | Eligible | Raw mean | Combined mean | Cautious mean |
|---|---:|---:|---:|---:|
| Persistent speed error | 6,590 | 8.94 m | 4.74 m | 6.38 m |
| New API delay | 8,380 | 3.45 m | 4.36 m | 3.49 m |
| Growing speed error | 7,857 | 4.91 m | 4.58 m | 4.74 m |

The eligibility count is the same for each method within a row. For example, 6,590 of 25,200 shifted histories were eligible under persistent error. The 4.74 m combined mean describes those 6,590, not all shifted aircraft.

## Exploratory checks

### How big was the shift?

Each cell gives successes out of 4,200 shifts of that magnitude in the confirmation subset, using the cautious method. Sizes were balanced. Size-specific comparisons were exploratory.

| Shift | Persistent speed error | New API delay | Growing speed error |
|---|---:|---:|---:|
| 10 m | 2 | 2 | 0 |
| 15 m | 38 | 166 | 101 |
| 20 m | 170 | 741 | 487 |
| 25 m | 452 | 1,336 | 963 |
| 40 m | 1,196 | 1,968 | 1,616 |
| 60 m | 1,265 | 2,108 | 1,676 |

The current system misses almost all 10 m shifts. Even at 60 m, the best of these three cautious results is just over half. A withheld estimate is inconclusive.

### When do unshifted aircraft trigger?

| Additional condition | False controls / 12,600 | Cautious successes / 25,200 |
|---|---:|---:|
| Stable timing | 0 | 6,581 |
| Three-second side receiver outage | 43 | 2,070 |
| Additional 150 ms timing jitter | 92 | 2,663 |
| Both timing paths delayed | 2,833 | 1,469 |
| Unreported older position state | 2,764 | 2,095 |
| Older position and persistent speed error | 1,716 | 1,839 |

The low count under stable clocks is a poor guide to the case where the two sources inherit the same error. Independent measurement and exposure times are more useful than two copies of the same timestamp.

### All complete blocks

The full run includes the confirmation subset. It is an exploratory summary of 486,000 shifted histories and 243,000 controls per condition. It is not a second independent replication.

| Condition | Raw | Combined | Cautious | False controls | Cautious vs raw, pp |
|---|---:|---:|---:|---:|---:|
| Persistent speed error | 30,258 | 77,774 | 59,872 | 664 | +6.093 ± 0.048 |
| New API delay | 121,842 | 105,915 | 121,279 | 193 | −0.116 ± 0.007 |
| Growing speed error | 89,516 | 95,302 | 92,595 | 303 | +0.634 ± 0.030 |

## Related tests of timestamp uncertainty

Separate experiments asked whether an **initial response** was warranted when only some position measurement times were available. Their inputs and selection rules differ from the velocity comparison. Do not combine their counts.

- [Time-source reliability](IMAGE_QUALITY.md) showed how an accurate source label can coexist with an inaccurate clock. The source filter and a change in the decision threshold had different effects.
- [Clock jumps](IMAGE_BROAD.md) produced 1,054 false calls in 10,800 controls for the original direction network. Recalibration reduced that to four and retraining to nine on the same 0.95–1.65 s steps. Retraining recovered 269 precise backward results versus 32 after recalibration alone. On larger steps the retrained model still produced 71 false calls.
- [Calibration sensitivity](IMAGE_STABILITY.md) showed that the retraining advantage in precise backward counts held across 2,000 paired resamples of the calibration timing seeds. The false-alarm difference varied in sign.

## What actually ran

The requested window ran from 22:36:41 UTC on 26 December to 08:36:41 UTC on 27 December 2026. After an initial checkpoint, the bounded worker ran for **9 h 58 min 23 s** and recorded its deadline stop at 08:36:41 UTC. The last complete checkpoint was written at 08:36:40.781. The writer lock was released and no partial batch remained. Only reporting, verification and publication followed the cutoff.

We checked all 24,309 saved batches. They contain 9,480,510 simulated histories, including controls. Nine final batches fell short of a balanced block. Excluding these leaves **9,477,000 histories in 1,350 complete blocks**. Each replay covered up to 16 simulated seconds. No new real flight hours were collected. The views were reused across timing draws. Counts from the confirmation subset are already included in the whole-run total.

The predeclared confirmation subset consists of 70 complete blocks, batches 23,040 through 24,299 inclusive. The [plan](FORWARD_PLAN.md) was recorded when the latest observed batch was 22,305. This reserves timing draws only. It does not provide an independent test of airport scenery, camera mounting or aircraft appearance.

## What the comparison measures

The 1 Hz snapshot stream is paired with a **separate simulated source of receipt times**. The second stream normally sees two position pulses per second. It can match a snapshot to a pulse using an opaque key, or briefly reuse a recent delay estimate when a match is missing. The key links reports across streams. It provides no camera identity. This setup assumes information that a single public API may lack. See [the single-feed study](IMAGE_LOCAL.md) and [the separate timestamp-source experiments](IMAGE_BROAD.md) for different inputs.

Ten fixed synthetic camera clips show A320neo and DA62 departures and landings. Each balanced block has 18 timing draws, covering 10, 15, 20, 25, 40 and 60 m in both directions with onset at −2, 0 or +2 seconds relative to a delay transition. Each draw is run on all ten views and thirteen conditions with a matched unshifted control. The two review times use the same histories. Views recur across blocks, so counts are simulated replays rather than unique flights.

Snapshots have a 15% random drop probability and a 12% chance of duplicate delivery. The additional hidden delay is 0.16–0.64 s in the step condition. The side channel has its own loss and queueing. The persistent speed error is randomly signed at 1–3 m/s. The growing error reaches a similar magnitude over two seconds starting 4–10 s into the clip. The hidden state-age challenge makes the position 0.10–0.65 s older without a corresponding clock update. These are experimental perturbations, not measured provider distributions.

### How the three estimates differ

- **Raw** revises the displacement at the original response boundary using the delivered report sequence.
- **Always combine** uses reported motion and the camera trajectory together for the speed correction. They share velocity samples.
- **Cautious** selects the combined estimate only if the [frozen speed-error classifier](VELOCITY_BIAS.md) clears its threshold, there is usable camera information and the two estimates agree in sign. Otherwise it keeps raw.

The camera comparison uses observations delivered by the respective review time. At +3.5 s we use the latest available update within the horizon. The evaluation knows the injected sign, onset and verified visual association. These labels and control outcomes are excluded from the estimator inputs.

A success requires a quiet matched control, a response after onset, verified association, correct initial and revised signs and an absolute error no greater than 5 m. Misses remain in the denominator. The control counts are first responses shared by all distance methods. Changing a distance cannot suppress a false initial response. Errors in metres are means over eligible histories only, including estimates that changed sign. Uncertainty is one paired standard error across complete blocks of 18 timing draws, conditional on the ten reused recordings.

## Reproduce and inspect

- The [analysis plan](FORWARD_PLAN.md) specifies the original comparison, cut point and reproduction commands. The [public table](metrics/pulse/forward_final.csv) includes all twelve estimates, both review times, all six sizes, pooled results and both timing ranges.
- Run `python airwatch/forward_check.py` from the repository root with standard Python 3 to check public counts and print the planned comparisons. It needs no raw camera data. Independent regeneration of estimates requires the local study archives.
- The [ordered episode audit](IMAGE_SESSION.md) checks what an individual camera and 1 Hz feed supplied. The [virtual tower](TOWER.md) demonstrates the image-only aircraft type classifier separately. The clock studies have not been enabled as operational tower alerts.
- Before evaluating the method on the roof, verify the feed's time fields against an independent clock. Follow the [phone pilot checklist](PHONE_PILOT.md), keep complete quiet intervals and reserve different days for calibration and evaluation. A discrepancy alone cannot identify spoofing or jamming.
