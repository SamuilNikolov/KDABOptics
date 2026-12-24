# Does more camera evidence resolve hidden age?

**Extra observations helped with a growing delay. They did little when the delayed feed caught up.** The most useful improvement across both directions was a separate timestamp for the same position message, checked against a camera and a physical motion model. If the second clock jumps, the same procedure can produce a large number of false indications.

[Earlier direction effect](TRANSFER.md) · [Independent clock](LATE_CLOCK.md) · [Evaluation code](../airwatch/sequence_eval.py) · [Replay](../airwatch/sequence_stream.py)

## Try a short replay

In the [Airwatch environment](RECOGNITION.md), the examples use checked-in synthetic recordings and [fitted parameters](metrics/latency936/sequence/models.json). No training, receiver access or private scene files are needed for the demo.

```powershell
python -m airwatch.sequence_stream --demo
python -m airwatch.sequence_stream --demo --policy history_twice
python -m airwatch.sequence_stream --demo --policy invariant
python -m airwatch.sequence_stream --events tape.jsonl --id DEMO --policy history
```

Start a new stream per target and 16-second trial. Supply the [ordinary arrival format](EPOCH_RESULTS.md) with position-specific times, optical bearings and ticks. The `sequence` field is empty until a response. It reports the original motion distance, estimated distance, response kind and compatibility with the existing clock allowance. The first response remains unchanged. For `first` and `history`, compatible responses during the next three seconds are marked as revisions at their actual release times. Other responses are labeled later. Never substitute a revised estimate at the earlier alert time.

For the −25 m displacement combined with extra delay, the five-report history model first estimates −33.71 m on the Airbus at 2.01 s and revises it to −28.21 m at 4.68 s. The Diamond changes from −32.83 m at 1.72 s to −27.46 m at 4.46 s. Neither case detects the opposite +25 m cancellation. These examples illustrate the update logic. The quantitative tests below count every scheduled trial.

## Paired first decisions

All camera methods require a continuous linked optical residual over 2 m at the decision. A credited estimate requires a post-onset response, correct initial sign, a verified camera association at scoring time, and silence on the identical unshifted history. Misses count against the denominator. The model has no access to identity labels, actual injection time, displacement, scenario name, or final recording length. A separate motion-only comparison has no optical requirement.

The [primary test](metrics/latency936/sequence/test.csv) has 480 clean histories and 960 signed interventions per method, magnitude and condition. It reuses ten synthetic A320neo and DA62 recordings with new timing draws. Those aircraft were excluded from training and threshold setting. Results below are for ±25 m at 1 Hz.

| Rule | Delay increases, within 5 m | Clean alerts | Delay decreases, within 5 m | Clean alerts |
|---|---:|---:|---:|---:|
| Previous network, first response | 75 | 1 | 3 | 4 |
| Require two consecutive responses | 98 | 7 | 5 | 3 |
| Require three | 95 | 5 | 3 | 1 |
| Five-report history network | 76 | 7 | 5 | 0 |
| History plus revision | 100 | 7 | 3 | 0 |
| History with two responses | 96 | 3 | 6 | 2 |
| History normalized to the estimated sign | 39 | 8 | 72 | 2 |

When delay increased, 98 of the original network’s 281 credited first responses included only **one** physically displaced report. Two consecutive decisions removed those cases and increased median delay from 2.16 to 3.09 seconds among credited signs. The two-response history rule reached 96/960 within tolerance, an increase of 2.19 percentage points with paired Monte Carlo SE 1.01. Only four of these estimates were for forward displacements. During recovery all 72 successes for the sign-normalized rule were forward. **The problem of a shift cancelling the clock change remains.**

[Additional tests](metrics/latency936/sequence/stress.csv) shift position 2 s before, at or 2 s after a clock change. With simultaneous recovery and ±42 m shifts, sign normalization gave 98/480 within 5 m versus 47/480 for ordinary history. During a simultaneous delay increase it gave 63 versus 113. In the velocity-bias stress case, eight of 240 clean histories triggered the history rule. These results do not establish a general 1% false indication rate.

## Independent timing versus more optical votes

![Replication showing correct distance estimates and false indications under different clock failures](metrics/latency936/sequence/clocks.png)

The [asynchronous experiment](metrics/latency936/sequence/witness.csv) uses ±25 m, 360 matched controls and 720 shifted histories per condition. Both clocks see the same positions and images. The second supplies matched position timestamps with 50 ms noise, asynchronous arrivals, missing tags and a causal filter allowing at most 450 ms additional wait. Shift timing is balanced before, at and after the clock change. Use the `all` rows for pooled counts. Unlike the primary test, only a third of shifts coincide with the change.

With the physical velocity-bias and camera rule (`joint`), the extra timestamp raised the number of estimates within 5 m from **42 to 170** for an increasing delay and **46 to 164** during recovery. Paired improvements were 17.78 ± 1.59 and 16.39 ± 1.78 percentage points respectively. Clean indications fell from 97 and 35 to zero in both conditions. In the increase case the 170 successes split 88 forward and 82 backward. Recovery split 90 and 74.

A [fresh replication](metrics/latency936/sequence/repeat.csv) uses the same design with new timing draws. Each cell shows **within 5 m out of 720 / false responses out of 360**. The two-screen rule requires agreement between the original history network on declared epochs and the physical camera check on revised epochs. Both must respond in the same direction within three seconds. It uses the revised motion estimate only after both responses arrive.

| Condition | Physical, declared time | Physical, filtered time | Learned history, filtered time | Two screens |
|---|---:|---:|---:|---:|
| Stable | 227 / 0 | 204 / 0 | 16 / 0 | 42 / 0 |
| Increasing delay | 53 / 91 | 174 / 2 | 177 / 3 | 62 / 0 |
| Recovery | 46 / 39 | 191 / 0 | 50 / 1 | 45 / 0 |
| Noisy reference | 53 / 91 | 132 / 8 | 169 / 12 | 44 / 0 |
| Shared stale cache | 53 / 91 | 49 / 82 | 79 / 5 | 17 / 1 |
| Only reference jumps | 227 / 0 | 55 / 88 | 34 / 94 | 18 / 0 |

The repeated test shows the risk of automatically treating a second timestamp as independent. Requiring agreement loses most detections. Dropping the explicit age, transport and gap fields from training reduced reference-jump false responses from 94 to 33, but increasing-delay successes also fell from 177 to 25. Derived kinematics still use reported time. Neither a model nor an additional timestamp proves spoofing or jamming.

## Implementation and scoring

* [Dense histories](../airwatch/sequence_data.py) retain every valid motion fit, including weak ones. The original model retains its absolute standardized score floor of 2.5. New networks use the last five available fixes, per-interval velocity integration errors, gaps, speed changes, reported age and optical residuals through an unbroken link. The proposal-only comparator removes the five-fix suffix. The motion ablation removes optical features. A camera gate can still be applied separately. The sign-normalized variant reflects directional observations using the estimated sign and reverses its predicted quantiles on return. Balanced training uses only ordinary, increasing and recovering ages.
* Each new model uses [the shared optimizer](../airwatch/transfer_model.py) for 12 epochs. Positive training windows require two true pre-change and two post-change fixes with a correct sign. At inference, fitted counts are available but true counts never enter prediction. Earlier data and future recording length are excluded from the five-fix suffix. Training draws amplitudes from 7–36 and 36–72 m and includes both directions. Individual profiles and repeated recordings remain correlated.
* [Calibration](metrics/latency936/sequence/calibration.csv) uses 672 independent timing draws per profile on 14 training-type recordings. Each rule uses one threshold across profiles with at most six clean exceedances on each. This differs from the previous experiment's thresholds. Repeated rules take the minimum of successive same-sign camera scores, separated by at most 2.6 s each. Scores can overlap in their supporting observations. The stable rule additionally requires the fitted post-change count to increase by one. Revisions retain the last matching response up to 3 s later, including no change if no revision arrived.
* `signed` and `within5` describe the initial motion estimate. `corrected` uses the learned distance or the latest allowed revision. A wrong later link disqualifies the revision without changing the earlier score. `ahead` and `behind` partition the corrected count. `one_fix` counts credited responses with only one shifted fix. `mixed` counts those whose fitted post-change window contains pre-change reports. `delay_p50` and `extra_p50` are medians over credited signs, with zero extra time for unchanged results. Paired errors group all clips and signs by seed. Counts reuse controls across magnitudes, timing policies and reference-only perturbations. Do not total them as independent flights.

## Reproduction

The following requires the local hash-checked Cadence836 camera cache and CPU PyTorch. Choose fresh output names. The sequence generators resume completed seeds within the same design.

```powershell
$r = 'Results/Recognition/weather'
$s = "$r/Sequences"
$m = "$r/Sequence.json"
$d = "$r/SequenceResults"
python -m airwatch.sequence_data "$r/Cadence836" $s
python -m airwatch.sequence_fit $s $m
python -m airwatch.sequence_eval $s $m $d
python -m airwatch.sequence_witness "$r/SequenceClock" --cache "$r/Cadence836" --models $m --cuts "$d/cuts.json" --report "$r/witness.csv"
python -m airwatch.sequence_witness "$r/SequenceRepeat" --cache "$r/Cadence836" --start 770000
python -m airwatch.sequence_repeat $s "$r/SequenceRepeat" $m "$r/repeat.csv"
python -m unittest airwatch.test_sequence airwatch.test_sequence_tables
python -m airwatch.sequence_plot
```

The splits start at seeds 765000, 766000, 767000 and 768000 with 32 training, 48 calibration, 48 held-out and 24 stress seeds. The two independent-clock experiments begin at 769000 and 770000 with 36 seeds each. The replication followed inspection of the first timestamp comparison. No inference speed, field accuracy or real-time receiver reliability is claimed from these simulation counts.
