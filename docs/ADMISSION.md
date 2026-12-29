# Dropping pairs before stereo inference

**Processing 20 pairs per second reduced missed 50 ms deadlines from 25 to 13 in one block and from 80 to 11 in the other.** All three rates still offered the same 655 scheduled optical queries per block. The benefit varied by recording and system load.

[Paired timing and accuracy](metrics/admit.csv) · [Runner](../airwatch/admit_stereo.py) · [Audit](../airwatch/admit_audit.py) · [Earlier repeats](PACED_STEREO.md#does-the-midday-slowdown-repeat)

## Replay the detectors, including their internal histories

Use the same five midday KDAB recordings and a moving second camera. Run both eyes in parallel with one pair in flight. Decode and transform the original 30 Hz inputs. Pass both images to registration, detection and grouping at 30, 25 or 20 pairs per second on average. At 25, drop slot 2 modulo 6. At 20, drop slot 2 modulo 3. Both preserve every 10 Hz query. The two reduced schedules have uneven spacing. Reverse order within each recording on the second block and change the starting recording.

The clock starts with the first ready pair. The deadline runs from the scheduled exposure to grouped output. Each block has 2,400 available pairs and 655 queries. The last two columns give histories meeting both early and late evidence requirements on 1,280 simulated report histories. The first requires a direct fit within 50 ms. The second permits up to 200 ms of velocity projection with a stop on a known failed fit.

| Block | Rate | Admitted | Query p95 (ms) | Over 50 ms | Direct positions | Direct histories | With projection |
|---|---:|---:|---:|---:|---:|---:|---:|
| First | 30 | 2,400 | 45.05 | 25 | 584 | 1,038 | 1,110 |
| First | 25 | 2,000 | 37.95 | 12 | 594 | 1,073 | 1,110 |
| First | 20 | 1,600 | 42.93 | 13 | 595 | 1,070 | 1,110 |
| Reversed | 30 | 2,400 | 130.53 | 80 | 526 | 916 | 1,110 |
| Reversed | 25 | 2,000 | 45.08 | 23 | 583 | 1,063 | 1,110 |
| Reversed | 20 | 1,600 | 42.86 | 11 | 599 | 1,091 | 1,110 |

All 30 replays locked their selected pair at slot 60. Every admitted view registered. At 30 Hz both eyes reproduced every earlier detection. At 25 and 20 Hz each eye differed from its full-rate trace at 1,965 of 2,000 and 1,570 of 1,600 retained epochs per block. Any difference in a detection record counts. Changing frame history can alter the tracker even on identical pixels.

## Where the gains came from

On the second crossing the 30 Hz run missed 77 deadlines and had no eligible direct 1 Hz histories. At 20 Hz it missed two and supported 185 of 256 histories. The first crossing had eight and seven misses respectively. Neither change establishes a fixed rate guarantee. Background memory pressure delayed some starts. An offline numerical comparison overlapped part of the first DA62 block. Excluding that recording in both blocks left 14 versus 10 and 80 versus 11 misses at 30 and 20 Hz. Other background load was uncontrolled.

At all rates the offline fits yielded 606 supported positions per block. With the failure-aware projection they again yielded 606. Over the two blocks 102 of those positions at 30 Hz needed projection compared with 18 at 20 Hz. Both had 12 absolute along-axis errors at least 20 m. Those counts include repeats. A direct 25 Hz comparison produced one false direction in the first crossing. None appeared under the 50 ms projection policy. The unadjusted crossing still had 11.79 m offline displacement MAE at 20 Hz and only three of 190 backward detections at −25 m. Faster availability does not resolve this optical bias.

## Reproduce

Use the same source archives as the [paced stereo experiment](PACED_STEREO.md). The timed work excludes the subsequent radio comparisons. Start with one numerical thread and a future deadline.

```powershell
python -B -m airwatch.admit_stereo Results/paced.sqlite Results/rotation Results/Original/pair Results/NewWeather/pair Results/admission --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m airwatch.admit_audit Results/rotation.sqlite Results/paced.sqlite Results/rotation Results/admission Results/admit.sqlite
python -B -m airwatch.admit_report Results/admit.sqlite Results/admit.csv
python -B -m unittest airwatch.test_admit_stereo
```

The local version 1 archive preserves 14,400 admission decisions, 12,000 measured timings, 3,930 offline states, 35,370 policy queries and 69,120 radio outcomes. Match on source, block and slot, tick or draw. Times use seconds unless labeled ms. Errors are metres and metres per second. All relative counts use the matching 30 Hz policy in the same block. Worst gaps include initial acquisition. Table subsets overlap and the second block repeats the inputs. The trial used the original optical anchor and paired timing model. No live rate changed.
