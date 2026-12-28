# Testing a separate exposure clock

**A simulated independent mark plus a reliable frame counter recovered 1,049 usable histories without a false direction in the overloaded FIFO replay.** Relying on the time recognition finished had produced 1,269 false directions on the same 3,072 scheduled histories. Sharing a 600 ms error between camera timestamp and reference mark caused 1,009 false directions out of 1,049 usable histories even with the frame counter.

[All 105 comparisons](metrics/frame_witness.csv) · [Timing rules](../airwatch/frame_witness.py) · [Paced camera clocks](PACED_CLOCKS.md)

This is a hypothetical clock instrument test. The image processing times are measured. The marks, frame counter and bounded report age measurements are simulated. No physical timing hardware was tested. The recorded queue still delays a decision even if the exposure time is recovered.

## An unreliable timestamp under load

The [irregular output follow-up](IRREGULAR_CLOCKS.md) tests dropped frame counts, a separate elapsed timer, reference drift and clock resets.

Use all exact exposures, without a processing deadline. Hold the track, 1 Hz draw, measurement noise and delivered packets fixed. Supply the time processing finished as the erroneous camera reading. Compare five online rules. The two-window 20 m comparison needs at least three usable measurements in each window.

| Clock rule | Usable / 3,072 | False direction at zero | Correct −40 m | Correct +40 m |
|---|---:|---:|---:|---:|
| Use completion tag | 1,269 | 1,269 | 0 | 1,269 |
| Direct marks only | 579 | 0 | 579 | 579 |
| Carry prior offset forward | 1,049 | 24 | 1,001 | 1,049 |
| Advance by frame count | 1,049 | 0 | 1,049 | 1,049 |
| Require agreement between both transfers | 579 | 0 | 579 | 579 |

Holding the prior correction assumes that the time between successive camera tags follows the exposure interval. A growing queue breaks that assumption. In 836 of the usable histories this rule transferred a prior mark across a missing one. In all 836, at least one usable timestamp lay outside its reported bound. In 24 cases the timing error was large enough to cross the final decision threshold. A clean classification count alone can conceal a timing failure.

## What if the clock jumps during an outage?

Stop the simulated reference pulses at 11.5 s into the recording. Apply a positive 600 ms step at the same instant to the camera tag, the counter expressed in seconds or both. Here are false directions divided by usable histories with no injected displacement. A dash indicates no usable two-window comparison.

| Affected signal | Hold offset | Advance by count | Require agreement |
|---|---:|---:|---:|
| Tag only | 558 / 1,017 | 0 / 1,017 | — |
| Counter only | 0 / 882 | 298 / 882 | — |
| Tag and counter together | 298 / 882 | 298 / 882 | 298 / 882 |

Agreement removed every usable comparison during the single-channel jumps. When both channels jumped together, they agreed on the wrong time. The counter fault also shortened coverage by moving some exposures beyond the transfer horizon. In a different scenario with **no extra outage**, adding the same 600 ms bias to the camera and its supposed reference produced 550 false directions in 579 usable direct-mark histories. An independently calibrated reference is essential to interpret the transfer.

## Procedure and data

- The original four views, three timing repeats and 256 report histories per view and repeat produce 3,072 scheduled histories per worker. Only two views had usable full comparisons. Each rule reuses these histories. The fresh random draws apply to the simulated timing marks and their availability.
- At each of ten requested epochs, draw a uniform mark error between −10 and +10 ms and independently drop a mark with probability 0.25. The seed is 674045 plus 100 times the repeat index plus the view index. Schedules share the exact same errors and losses. Before any imposed outage 22,968 of 30,720 potential marks per worker were present. A mark can enter the comparison only on a camera solution. A missing radio report does not prevent observing the camera mark.
- On an observed mark use its ±10 ms interval. Without one, the hold rule advances the prior reference by elapsed tag time. The index rule advances it by the difference of exposure sequence numbers divided by the nominal 30 Hz camera rate. It assumes that the camera sequence counts exposures across discarded jobs. Neither rule looks at future marks. Transfer is limited to 3.2 s in the counter domain, with 2 ms of extra allowance per second of separation. Agreement requires overlapping transferred bounds and uses their outer span.
- Retain the earlier ±50 ms report-age allowance. Expand the raw camera tag by ±20 ms. For the completion case the raw tag includes the original camera bias. Reconstruct the prior report-age readings from the stored intervals and original noise seed. The zero control must reproduce every original nominal exposure interval within one micrometre. The checker also reconciles signed outcomes at both raw timestamp choices.
- Differences between recipes are diagnostics of this setup. The counter rule benefits from the simulator's exact 30 Hz sequence. The test does not establish a similar bound for an online recording or a phone. In particular, output frame numbers after edits or re-encoding may not preserve original camera exposure counts.

```powershell
python -B -m airwatch.frame_witness Results/paced-clocks.sqlite Results/witness.sqlite Results/frame_witness.csv
python -B -m airwatch.check_frame_witness
python -B -m unittest airwatch.test_frame_witness
```

The private version 1 SQLite file preserves 92,160 mark opportunities and 322,560 method and scenario rows. Join by run, draw and packet to the source exact-exposure records. For each rule and condition retain early and late support, transferred samples, disagreements, interval misses, absolute bounds and all three decisions. Missing cases stay in the denominator. The public summary records separate losses for insufficient early support and insufficient late support after the early window passed.
