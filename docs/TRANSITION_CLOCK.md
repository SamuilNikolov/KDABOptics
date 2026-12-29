# When does a displacement begin or clear?

**A five-report summary can describe the past correctly and still give the wrong answer about the last report.** Under sparse timing, a +25 m shift affecting just the final scheduled report left 2,118 of 2,832 window estimates entirely inside ±20 m. Requiring agreement with the latest measurement cut that count to nine. It also left zero confirmed detections at the first opportunity. The other outcomes were 2,266 unresolved and 557 missing.

[All outcomes and paired differences](metrics/transition_clock.csv) · [Decision logic](../airwatch/transition_clock.py) · [Experiment](../airwatch/transition_study.py) · [Previous steady shifts](SPARSE_EPOCHS.md)

## What is being measured?

Use the [receiver replay](RECEIPT_CLOCK.md) with one stereo pair in flight, 50 ms receiver wait and a 4 m point correction. All five late reports have an additional hidden 500 ms of position age. Offset the reported along-axis coordinates by ±25 or ±40 m. Either introduce the offset or remove it for the final one to four scheduled opportunities. Include steady offsets and an unchanged control. These are 37 counterfactuals on the same 1 Hz draws. The target is the displacement of the **last scheduled report** even when it is lost. It says nothing about subsequent aircraft motion. Opportunity count measures duration in this replay, not the time to detection on a continuously monitored flight.

Of 3,840 histories, 2,832 had enough usable comparisons in both windows. The raised arrival had none in sunset or cold-front conditions. Among the 2,832 histories, 391 lost the last packet and 166 lacked a final optical fit. Keep all 557 in the comparisons. Repeated draws on 15 recordings are grouped by five underlying passages.

## Compare the current report with a recent one

Each interval votes behind or ahead beyond ±20 m, inside if wholly between those limits, and unresolved otherwise. The original window uses tagged medians, agreement when exactly two tags are present and age reserves below two. The new `either` rule requires the current interval to vote the same way as the immediately preceding one **or** the window. The window includes the current report, so these votes are dependent. An unavailable current comparison yields missing. A disagreement stays unresolved.

Here independent timestamps are randomly missing 40% of the time. Each cell counts histories out of 2,832. In the first three rows a correct result is a forward call. In the last two a correct result is inside the band. Missing and unresolved are separate from incorrect decisions.

| +25 m scenario | Window correct / wrong | Either correct / wrong | Either unresolved / missing |
|---|---:|---:|---:|
| Shift present throughout | 1,785 / 9 | 927 / 3 | 1,345 / 557 |
| Shift starts on final report | 0 / 2,118 | 0 / 9 | 2,266 / 557 |
| Shift on final two reports | 238 / 1,508 | 493 / 10 | 1,772 / 557 |
| Cleared on final report | 20 / 1,429 | 20 / 0 | 2,255 / 557 |
| Cleared for two reports | 629 / 858 | 1,052 / 0 | 1,223 / 557 |

With −25 m on the final two reports, the window gave 204 correct and 1,566 wrong answers. The same current check gave 402 correct and 35 wrong. Steady backward detections fell from 1,433 to 720. The cost of preventing stale claims is substantial.

## Challenges to the timing evidence

* Checking only that a final tag exists still gave 963 false inside calls on the final-report +25 m onset. The final interval itself must be considered.
* Using just the final report gave 1,114 detections on that onset. On unchanged controls with the tag at the fifth opportunity moved 500 ms early or late, this rule produced 357 or 274 false directions. The combined rule produced zero on those particular controls. The fault affects only histories with a usable tag in slot five.
* With tags allowed only on the first two reports, an offset present only on those two yielded 1,377 stale forward calls from the window. The combined rule gave zero but confirmed recovery just 453 times. When the shift instead began after the tags stopped, the combined rule detected none of the +25 m shifts. All 2,832 histories remained missing or unresolved.
* When the second clock shared the stale position epoch, the combined rule still gave **190 false directions at zero shift**. These experiments cannot establish independent timing, identify interference or validate field performance.

For a display, keep a historical estimate separate from an indication about the last report. Leave an absent observation missing and show unresolved cases explicitly. No live decision rule changed.

## Reproduction and statistical use

The [continuous 1 Hz replay](ROLLING_EVIDENCE.md) measures the first and second consecutive correct responses, including histories that never reached confirmation.

```powershell
python -B -m airwatch.transition_study Results/receipt.sqlite Results/sparse.sqlite Results/transitions.sqlite
python -B -m airwatch.transition_clock_report Results/transitions.sqlite Results/transition_clock.csv
python -B -m unittest airwatch.test_transition_clock
```

The version 1 private database keeps all histories and their original failure reasons. The `results` view joins 628,704 supported window rows to the recording, seed, clock, draw, schedule and parent variant. For unsupported histories use `histories` separately. Match across tests by recording and draw. Join to the parent by variant and draw for packet status and clock errors. Evidence bounds for the last two reports are before displacement, in metres. Add the corresponding test offsets to reconstruct each vote. Window bounds already include the offset. Codes are −1 behind, 0 inside, 1 ahead, 2 unresolved and 3 missing. Summary changes use the original window on the identical clock and schedule. The other controls require just a final tag, use the current report alone, require current plus window, or require the last two observations to agree.

The study checked all unshifted sparse, outage and shared-clock intervals against the previous archive. A separate scalar calculation reproduced 175,824 actions on 29,304 windows, using every eligible draw whose index was divisible by 23. Only aggregates are public.
