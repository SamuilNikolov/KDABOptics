# Do recent scores help when the light changes?

A short relative threshold recovered four additional correct engine pairs on the Bucharest sunset recording at the cost of one wrong answer. Applied in the other direction, the same selection procedure kept only two correct pairs in Birmingham. **Neither recording supports choosing a universal relative threshold.**

[Cross-recording results](metrics/relative_peak.csv) · [Trailing scores](../airwatch/relative_peak.py) · [Replay](../airwatch/relative_study.py) · [Absolute thresholds](CLIP_CHOICE.md)

## Transfer in both directions

Require three linked winning proposals and use the other recording to select the threshold. Each wrong answer costs three correct answers in the selection score. Each cell gives **correct / wrong / withheld** among the 19 scorable exposures. The six measured timing blocks repeated these outcomes exactly. The four uncertain Birmingham and five uncertain Bucharest reviews are scored separately.

| Evaluation clip | Absolute | Previous 0.5 s | Previous 1 s | Previous 2 s |
|---|---|---|---|---|
| Bucharest | 4 / 0 / 15 | 8 / 1 / 10 | 11 / 2 / 6 | 11 / 2 / 6 |
| Birmingham | 15 / 2 / 2 | 2 / 0 / 17 | 10 / 1 / 8 | 11 / 1 / 7 |

For the 1 s window on Bucharest, the donor selected no score screening. The result equals the fixed three-frame confirmation rule. For 0.5 s on Bucharest, the cutoff was zero relative to the preceding mean. One reviewed score was too close to resolve at the saved precision. In Birmingham the 0.5 s cutoff learned in Bucharest was 0.02 above the preceding mean and suppressed most useful outputs.

## Design and reproduction

Use the same two workers, first-in first-out queue and measured [real-video review schedule](PEAK_CADENCE.md). All scored exposures arrived on time in this configuration. Before each frame, average preceding rank-one scores in the specified time window, excluding the current exposure. Use all available preceding proposals, even if they were never reviewed or displayed. Require at least five. Compare the current top score minus that mean against offsets from −0.16 to 0.16 in 0.02 steps. Include an option to skip screening and another to withhold every output. Absolute and relative thresholds are selected independently for each tracking mode on the other clip. This differs from selecting the mode itself across clips.

The archived worker measurements preserve replacements when the top score changes by more than 0.00001. Withhold a relative result within 0.00002 of the threshold to account for uncertainty in both scores. The real recordings have already informed development. Additional independent clips and exposure labels are needed before making claims about lighting robustness.

```powershell
python -B -m airwatch.relative_study Results/clip-choice.sqlite Results/workers.sqlite Results/peaks.sqlite Results/relative-peak.sqlite Results/relative_peak.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_relative_peak
```

The local v1 archive preserves 14,922 trailing means and contributor counts, the event sequence for each threshold and 80 selection tests. Join each test to the grid by recording, mode, rule and index, using the target for evaluation or donor for selection. Event order follows the parent reviews by timing block then frame. A blank floor means the no-screening option. The CSV retains all six repeats and compares with the selected absolute threshold in that mode. This test changes no live controls.
