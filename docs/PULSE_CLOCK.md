# Can receipt timing distinguish a shared queue from displacement?

A receiver that timestamps after the same queue as the API can reinforce a false position change. We tested whether the spacing of messages near a camera-supported change gives enough warning to withhold a response.

**Timing alone was weak when the delay started.** A direction-aware rule marked 11 of 109 false responses at onset. It marked 51 of 89 when the delay cleared, at the cost of suppressing 101 correctly signed ahead responses in that condition. Only seven of the suppressed estimates were within 5 m. Withholding every marked response would sacrifice useful information. Keep the rule diagnostic.

[All methods and counts](metrics/pulse/timing.csv) · [Matching assumptions](POSITION_JOIN.md) · [Speed error](VELOCITY_BIAS.md)

The [two receiver study](TWIN_CLOCK.md) tests whether an independently timed copy can resolve a shared queue and what happens if that copy is unavailable.

## What changes in a replay

Each of 54 evaluation seeds uses ten held synthetic camera recordings. Every scenario has 540 unshifted controls and 1,080 ±25 m displacements. Shift onset is two seconds before, concurrent with, or two seconds after a latency switch. Each history is at most 16 seconds. The API polls at 1 Hz with loss, variable delivery delay and duplicate reports. The side receiver observes nominal 2 Hz position updates. We assume matching opaque update tokens, a known aircraft, 15% independent loss on each path unless specified, and the existing short carry rule when a reference is missing.

An extra 160–640 ms delay affects the API at a random time. In the queue scenarios it also affects the receiver before timestamping. The clear scenarios begin delayed and recover. Normal updates have independent ±50 ms scheduling jitter about a periodic clock. Renewal accumulates ±100 ms interval jitter per update. Wander accumulates ±160 ms. Missed increases receiver loss to 40%. The alias case adds exactly 500 ms on both paths. State age leaves the receiver schedule intact while making the position and velocity states older together.

## Warnings at the first response

The table shows the aligned rule. The false column counts all unshifted responses before any withholding. The reduction is the percentage of **all controls** flagged with its paired standard error across seeds. The accurate column counts verified, correctly signed responses within 5 m after onset, regardless of the paired control. The last two columns include correct signs even when the magnitude was inaccurate.

| Scenario | False | Flagged false | Reduction, points ± SE | Accurate | Accurate lost | Ahead signs lost | Behind signs lost |
|---|---:|---:|---:|---:|---:|---:|---:|
| API only | 0 | 0 | 0 | 347 | 0 | 0 | 1 |
| Queue begins | 109 | 11 | 2.04 ± 0.55 | 80 | 3 | 3 | 24 |
| Queue clears | 89 | 51 | 9.44 ± 1.25 | 72 | 7 | 101 | 2 |
| Renewal, queue begins | 112 | 6 | 1.11 ± 0.51 | 88 | 0 | 1 | 27 |
| Renewal, queue clears | 91 | 46 | 8.52 ± 1.10 | 70 | 4 | 78 | 1 |
| Wander, queue begins | 118 | 6 | 1.11 ± 0.43 | 79 | 2 | 0 | 19 |
| Missed, queue begins | 83 | 4 | 0.74 ± 0.36 | 52 | 1 | 1 | 14 |
| State age | 137 | 0 | 0 | 71 | 1 | 0 | 7 |
| One-period delay | 211 | 0 | 0 | 49 | 0 | 0 | 11 |

A delay increase can look like a dropped message. Recovery can produce an unusually short interval that packet loss alone cannot explain. An older state may have no receipt signature. A receipt warning cannot distinguish a real shift coinciding with a delay change. Results are conditional on these clocks, clips and simulated faults. No real transmitter schedule or operational false alarm rate is inferred.

## Rules and safeguards

The first optical response fixes a candidate boundary between two report epochs. The rules see only its width, estimated metres, speed, uncertainty and receiver timestamps delivered by that decision, relative to the right epoch. They scan candidate receipt gaps overlapping this boundary with 60 ms tolerance and at least three receipts on each side.

* Gap measures departure from a single 500 ms period.
* Phase compares local circular means modulo 500 ms. A full-period change can escape this test.
* Surprise scores how unusual a gap is under a geometric mixture of missed emissions and Gaussian interval errors. Loss and jitter are estimated from nearby gaps outside the candidate set.
* Aligned compares the same mixture with and without the signed delay needed to explain the displacement. It broadens the alternative for metre uncertainty. This is a local score and does not explicitly model reordered emissions.

Each cutoff uses the empirical 97th percentile rounded up to an observed maximum across arms in 517 responsive ordinary histories on 18 separate development seeds and 14 other recordings. These are heuristic thresholds. Under 40% loss without a shared queue, the gap rule alone would lose 28 of 224 accurate estimates. CSV fields `paired` and `lost_paired` additionally require an originally quiet control. No method earns new successes from silencing a paired control. Standard errors cluster by seed and omit variation due to new footage.

## Reproduction

Use the local Cadence836 recordings and an unused output path. The generator checks a UTC deadline, disk space and a STOP file in the run or parent folder. Repeat with a later deadline to resume an incomplete run using the same source.

```powershell
$r = 'Results/Recognition/weather'
$until = [DateTimeOffset]::UtcNow.AddMinutes(30).ToString("o")
python -m airwatch.pulse_trials "$r/Cadence836" "$r/Pulses" --until $until
python -m airwatch.pulse_results "$r/Pulses" "$r/pulse.csv"
python -m unittest airwatch.test_pulse_clock
```
