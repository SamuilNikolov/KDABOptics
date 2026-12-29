# Does a real-video tracking rule transfer to another camera?

A high score threshold rejected every wrong engine pair in the sunset recording. It also discarded seven of the eleven correct pairs returned by the three-frame confirmation rule. The same threshold kept 15 of 19 correct pairs in Birmingham. A small number of confident answers can give a misleading impression of accuracy.

[All selection runs](metrics/clip_choice.csv) · [Selection rule](../airwatch/clip_choice.py) · [Evaluation](../airwatch/clip_choice_study.py) · [Parent timing trials](PEAK_CADENCE.md)

## Score each image once

The table uses two workers. All six measured timing repeats produced the same outcomes here, so counts below use each of the **19 scorable exposures per clip once**. Four Birmingham exposures and five Bucharest exposures with uncertain landmark reviews stay outside the score. A correct answer requires both engine landmarks within the original spacing-normalized tolerance. These results do not measure aircraft type, position, or ADS-B agreement.

| Evaluation clip | Rule | Correct | Wrong | Withheld | Issued on uncertain frames |
|---|---|---:|---:|---:|---:|
| Birmingham | Highest score | 17 | 2 | 0 | 4 |
| Birmingham | Three-frame confirmation | 15 | 2 | 2 | 1 |
| Birmingham | Chosen in Bucharest, penalty 3 | 15 | 2 | 2 | 1 |
| Birmingham | Chosen in Bucharest, penalty 6 | 15 | 1 | 3 | 0 |
| Bucharest | Highest score | 12 | 7 | 0 | 5 |
| Bucharest | Three-frame confirmation | 11 | 2 | 6 | 0 |
| Bucharest | Chosen in Birmingham, penalty 3 or 6 | 4 | 0 | 15 | 0 |

At a penalty of six, both donors selected the first-ranked pair with a minimum score of 0.60. At a penalty of three, Bucharest instead selected three-frame confirmation. When score screening was disabled, Birmingham selected the unrestricted winner at every penalty. Applied to Bucharest, that choice gave seven errors versus two under three-frame confirmation.

For a single worker, training on Birmingham selected first-in first-out processing at every penalty. In Bucharest this left 69 of 114 repeated scorable exposures late. A score threshold cannot recover an expired frame.

## Selection and limits

Hold worker count fixed. Using the other recording alone, maximize the number of on-time correct outputs minus a specified penalty times the on-time wrong outputs. No credit is assigned to a withheld or late answer. Break ties by fewer errors, then by fixed grid order. Compare seven tracking modes across three queue policies with and without 13 possible score thresholds. A threshold of 1 withholds every output. Screen after tracking, without changing the track state.

Both clips have been examined during development. Only the operating-point selection is held out. The two clips provide no independent estimate for new airports, weather or aircraft. The detector times omit decode, display and tracking. Keep the fixed controls when comparing additional recordings.

## Repeat

```powershell
python -B -m airwatch.clip_choice_study Results/peak-cadence.sqlite Results/workers.sqlite Results/peaks.sqlite Results/clip-choice.sqlite Results/clip_choice.csv --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m unittest airwatch.test_clip_choice
```

The CSV counts all six timing blocks. Penalty −1 identifies fixed controls. Tracker selection varies mode and queue only. Threshold selection also varies minimum score. Transitions compare matching exposures with fixed three-frame confirmation. The local v1 archive retains 1,638 grid scores, per-frame reviews and 72 choices with event sequences in block and frame order. Scores come from the original rank unless the worker archive recorded a replacement. Unrecorded score changes are bounded by 0.00001 and the replay refuses any threshold decision within that tolerance. Use the hashed parent to join the actual frames and timing data.
