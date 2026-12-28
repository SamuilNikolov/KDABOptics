# Two cameras at sunset

**An exposure change recovered some Cessna labels. It still produced dozens of wrong labels.** A separate stereo check withheld 919 of 1,009 unsupported position estimates in replay while retaining all 3,159 supported estimates. The two interventions answer different questions. The duplicate check cannot fix a wrong type on a real track.

These are repeated simulated views of two routes at KDAB. They do not measure accuracy on new flights or real cameras. Neither the published tower defaults nor the frozen clock study have changed.

## Exposure and processing load

We reran the [simultaneous pair](LIVE_PAIR.md) with fixed 1280 × 720 views, a 1024 cube, 16 simulated seconds per take and the multi-target tracker. Both sensors received the same exposure offset. Negative EV brightens the image. The 811 primary-only variant removes the backup motion classifier **and** its associated release guard. All other analysis settings were retained. Timings include two concurrent analyzers, group tracking and the original single lock. The extra fragment test below ran offline.

| Sunset take | Classifier | EV change | Pairs/s | End-to-end p95 | C172P matches | Correct votes | Wrong votes | No vote |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 6 | Guarded | 0 | 27.11 | 108 ms | 362 | 1 | 101 | 260 |
| 7 | Guarded | −1.5 | 24.44 | 114 ms | 326 | 188 | 76 | 62 |
| 8 | Guarded | −2.75 | 25.06 | 115 ms | 333 | 130 | 24 | 179 |
| 9 | Guarded | +1.5 | 23.61 | 117 ms | 307 | 0 | 13 | 294 |
| 10 | Primary only | 0 | 26.95 | 110 ms | 372 | 0 | 122 | 250 |
| 11 | Primary only | −1.5 | 26.42 | 110 ms | 353 | 230 | 54 | 69 |
| 12 | Primary only | −2.75 | 27.82 | 107 ms | 386 | 153 | 23 | 210 |

For take 11, 81.0% of published votes were correct but only 65.2% of matched slots got a correct label. Take 12 increased vote precision to 86.9% with correct labels on 39.6% of matches. In the retained snapshots the stronger brightening washed out much of the background. The table counts only matched Cessna slots after acquisition. All takes started with 480 opportunities. Missed slots, acquisition and unsupported decisions are separate losses.

Each row is a fresh render and a single timing run. Output slots differ with machine load, so this is exploratory. There was no 30 Hz sunset run. Do not infer a causal timing gain from these unrandomized runs. At −2.75 EV, the backlit DA42 take went from 478 to 480 pairs and from 91 to 69 ms p95 with primary only. Both gave **zero DA42 votes**, despite 69 and 71 position outputs.

[Stage timings](metrics/live_stages.csv) pool per-eye wall time. For take 7, search averaged 10.75 ms, the primary description 10.12 ms and backup 4.51 ms per eye. The slower eye averaged 29.16 ms. The full pair's processing p95 was 43.01 ms. Total delay also includes rendering, transport and queueing. Never add simultaneous eye timings. Search includes detection, association counts only the tracker step, gates cover filtering, and other includes recovery, outline preparation and uninstrumented analyzer work. The timer is opt-in and wraps individual prepared instances.

## One aircraft, two pieces

In the first five sunset runs, a third optical lock sat close to the taxiing Diamond. Its apparent width was about 4 m and a typical displacement was about 6.6 m from the aircraft. This is consistent with a bright wing fragment. The reference proximity check cannot identify which light or surface produced it. We counted a lock as unknown when it did not align uniquely with one simulated aircraft in at least 80% of opening matches in both views.

The [replay](../airwatch/fragment_guard.py) checks each ordered pair every 15 slots from the later lock. Only the preceding 60 slots are available. It requires at least 18 simultaneous matches spanning at least 18 slot intervals. In both eyes, the smaller-to-larger median width ratio must be at most 0.72. The median absolute offset must be below 1.1 larger widths horizontally and 0.2 vertically. The 80th percentile deviation from the median displacement must be under 0.10 larger widths.

The stereo rule additionally requires a median distance at most 10 m, an 80th percentile deviation from the median relative 3D displacement at most 5 m, and an estimated small width below 5.5 m. These are exploratory thresholds based on the early replay. Once suspicious, the smaller ID is withheld for the rest of that short recording. No label is transferred and no previous decision is withdrawn. The code uses pixel anchors, widths and calibration only. The reference aircraft enter scoring afterward.

| Rule | Unknown locks withheld | Unsupported positions remaining | Supported positions remaining |
|---|---:|---:|---:|
| Existing group tracker | 0/12 | 1,009 | 3,159 |
| Image agreement | 12/12 | 0 | 3,159 |
| Image and stereo agreement | 11/12 | 90 | 3,159 |

[All 52 locks](metrics/live_fragments.csv) cover 20 takes. Both checks retained all 40 supported locks. The stereo miss was the 960-wide take. All seven subsequent sunset runs lost their unsupported lock at acquisition. They reuse the same route. Persistent suppression can hide a legitimate track after a split or an ID change and has no release test yet.

## Why the image-only result is misleading

The [projected neighbor challenge](metrics/fragment_challenge.csv) supplies already-matched observations from pinhole cameras 28.28 m apart at 800 and 1,600 m range. Each range uses a noiseless example and 32 shared random seeds at 0.25 and 1 pixel independent Gaussian anchor noise. Widths are ideal. These are geometry tests conditional on acquisition, without a renderer, image detector, occlusion model or realistic spacing guarantees.

- For a parallel 11 m detection beside a 32 m detection separated by 45 m in depth, the image rule incorrectly withheld all 130 cases. The stereo check withheld none. Both retained the crossing cases.
- A partial neighbor 16 m farther away also survived all stereo checks. At only 7 m depth separation and 6.6 m across, the geometry became ambiguous. Stereo incorrectly suppressed both noiseless examples.
- At 1 pixel noise, stereo suppressed only 6 of 32 modeled fragments at 800 m and none at 1,600 m. Larger uncertainty makes the rule less willing to suppress. A surviving track cannot be treated as a confirmed aircraft.

## Reproduce

Run the [original eleven captures](LIVE_PAIR.md#reproduction) first, with the guarded models available. Use separate unused take numbers as below. The nine new runs include one guarded and one primary-only backlight test. Keep captures local. Use an empty output folder for tables.

```powershell
python -B -m unittest airwatch.test_live_exposure airwatch.test_live_pair airwatch.test_live_group
python -B airwatch/check_live_exposure.py
$common = @('--profile','guarded','--stages','--group')
python -B -m airwatch.live_capture trainer sunset 6 @common
python -B -m airwatch.live_capture trainer sunset 7 --ev-shift -1.5 @common
python -B -m airwatch.live_capture trainer sunset 8 --ev-shift -2.75 @common
python -B -m airwatch.live_capture trainer sunset 9 --ev-shift 1.5 @common
python -B -m airwatch.live_capture roll42 backlight 3 --ev-shift -2.75 @common
python -B -m airwatch.live_capture trainer sunset 10 --primary-only @common
python -B -m airwatch.live_capture trainer sunset 11 --primary-only --ev-shift -1.5 @common
python -B -m airwatch.live_capture trainer sunset 12 --primary-only --ev-shift -2.75 @common
python -B -m airwatch.live_capture roll42 backlight 4 --primary-only --ev-shift -2.75 @common
$runs = Get-ChildItem Results/PixelPair/live -Directory |
  Where-Object { $_.Name -match '^(roll42_(high-noon|cold-front)_[12]|roll42_backlight_[1-4]|trainer_sunset_([1-9]|1[0-2]))$' } |
  Sort-Object Name | Select-Object -ExpandProperty FullName
python -B -m airwatch.live_exposure Results @runs
python -B -m airwatch.fragment_challenge Results/fragment_challenge.csv
```

The original capture series checked exposure when the sensors settled. The current runner also rejects changes during playback. Three image pairs per take are retained locally for inspection. Replaying the full classifier on exactly the same pixels requires a separate recording.
