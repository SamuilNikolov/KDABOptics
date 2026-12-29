# Does a cleaner optical track give better 1 Hz discrepancy decisions?

**On the moving KDAB camera pair, the 10 m optical scatter limit removed 101 packet comparisons and changed no final confirmations under sparse independent timing at 0 or ±25 m.** Tightening to 5 m removed 3,790 comparisons. It prevented some wrong decisions by leaving more histories undecided.

[Matched results by timing, weather and detector](metrics/screen.csv) · [Screen and packet rules](../airwatch/screen_vote.py) · [Replay](../airwatch/screen_study.py) · [Clock calibration](TURN_SYNC.md) · [Optical quality checks](FIT_QUALITY.md)

## Camera quality cannot replace a trustworthy report timestamp

Each row uses the same 3,840 simulated histories on 15 recorded moving-camera passages. A hidden 500 ms delay begins with the seventh receipt opportunity. The camera uses measured processing times and a 50 ms wait. The table uses the [integer exposure grid](GRID_FIT.md) with no additional quality veto. A confirmation needs two agreeing votes in three report opportunities including the current one.

| Timing information | False direction at zero shift | Correct direction at −25 m | Correct direction at +25 m | False direction at +15 m |
|---|---:|---:|---:|---:|
| Primary clock alone | 926 | 3,298 | 0 | 57 |
| Auxiliary sharing the hidden delay | 611 | 2,854 | 1 | 23 |
| Sparse independent ages | 0 | 1,929 | 2,142 | 247 |
| Independent ages on every delivered report | 0 | 2,541 | 2,949 | 426 |

The operational comparison in this simulation uses a ±20 m threshold. A 15 m shift is inside it. Zero false directions at zero shift does **not** imply zero false directions near the boundary. At −15 m the sparse and complete independent timing cases had 40 and 57 false directions respectively. Better timing creates more opportunities to decide, including opportunities to make mistakes. The primary clock's apparent success for negative shifts reflects a severe bias in that direction. A camera veto cannot resolve a hidden report delay.

## Missing evidence has a cost

The sparse clock supplies a separate age reading with 60% probability. The table counts histories with at least one correct or wrong confirmation after the shift. A history can contain both. At ±25 m a wrong result here was an inside-threshold confirmation.

| Moving camera rule | Eligible histories | Zero shift confirmed inside | −25 m correct / wrong | +25 m correct / wrong |
|---|---:|---:|---:|---:|
| No veto | 3,315 | 3,070 | 1,929 / 314 | 2,142 / 90 |
| Scatter ≤10 m | 3,315 | 3,070 | 1,929 / 314 | 2,142 / 90 |
| Scatter ≤5 m | 3,230 | 2,814 | 1,914 / 117 | 1,922 / 80 |
| Scatter and forecast ≤10 m | 3,315 | 3,025 | 1,928 / 282 | 2,108 / 90 |

The tighter scatter limit eliminated 197 wrong −25 m histories. All 197 then had no confirmation. It also lost 220 correct +25 m histories. Of 49,920 packet opportunities before and after the change, 33,304 had a usable comparison before screening. A veto never promotes an older frame.

On 55 fixed Silhouette recordings under an assumed 50 ms service time, the tighter screen eliminated six sparse-clock false directions at zero shift. It also lost 1,601 correct inside confirmations. On the 55 fixed Guarded recordings there were no such false directions to remove and it lost 825 correct confirmations. Fixed and moving recordings overlap. Keep assumed and measured delivery separate. No live rule changed.

## Study design

Start with the same [13-opportunity replay](../airwatch/rolling_study.py), 256 draws per recording, seed 458081, receipt jitter, 15% independent packet loss, correlated spatial noise, base ages between 0 and 0.8 s, simulated camera timestamp offsets up to 20 ms and report age error up to 50 ms. A sparse missing age widens the possible extra delay to 0–1 s. The primary-only and shared age controls are blind to the extra delay. Use the latest eligible image at receipt, optical along-runway speed of at least 8 m/s and the original 70 ms combined timing allowance when an age is supplied. The camera and the reported aircraft are pre-associated.

The current projection must have at least three usable reports among the last five. Missing classifications and uncertain intervals remain distinct. The alarm direction needs at least two distinct agreeing votes in the last three, with no intervening decisive disagreement. Confirmation continues across the change without a reset. The first six report opportunities provide the unshifted history. The last seven are scored. A negative sign means the report trails the optical trajectory. The test injects shifts in a local replay only.

## Reproduction and statistical reuse

```powershell
python -B -m airwatch.screen_study Results/grid-fit.sqlite Results/cue-direction.sqlite Results/rolling.sqlite Results/distinct.sqlite Results/screen.sqlite --until YYYY-MM-DDTHH:MM:SS+00:00
python -B -m airwatch.screen_report Results/screen.sqlite Results/screen.csv
python -B -m unittest airwatch.test_screen_vote
```

The version 1 archive preserves source, take, profile, configuration, grouping keys and hashes. Use `schedules` for 125 assumed-delivery and 15 timed replays. The assumed arm gives each scheduled camera query a 50 ms processing delay and waits 50 ms. The timed arm uses the archived index and relative exposure for that exact history. Every original moving packet vote and confirmation is verified against the earlier archive before testing the new rules.

Decode zlib arrays in C order. Ticks are little-endian int16 with −1 for missing. Relative seconds and reported metres are little-endian float64. Each has shape (256,13). Status is uint8 with the same shape and includes missing input, slow, short and inconsistent outcomes. Votes are int8 of shape (7,2,256,9) ordered by shift, packet or confirmation, draw and decision time. Settings give codes and order. The first two decisions precede the shift.

In the CSV, `legacy` reproduces absolute-time subtraction. `original` uses the exact grid without a veto. All additional screens compare against the exact grid. `supported` counts at least one post-change result other than missing, including unresolved. `issued` requires a decisive outcome. `avoided_by_silence` counts formerly wrong histories that now produce no decision. Packet counts repeat across clocks and shifts. Do not pool overlapping subsets or treat repeated draws as new aircraft.
