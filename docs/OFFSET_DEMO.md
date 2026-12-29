# A day and rain replay of the A320neo arrival

The 24-second local replay uses the same simulated approach in two lighting conditions. The first 16 seconds show three consecutive comparisons. The last eight repeat the start in rain. The aircraft name comes from the scenario. All measurements and misses come from stored [rotating camera observations](ROTATING_ANCHOR.md) with [known-sky robust depth calibration](ANCHOR_DEPTH.md).

| Lighting | Receipts in replay time | Simulated ADS-B shift | Usable pairs | Horizontal gap | Outcome |
|---|---|---:|---:|---:|---|
| Midday | 3–6 s | 0 m | 4/4 | 4.5 m | Below 20 m |
| Midday | 7–10 s | 25 m ahead | 3/4 | 18.9 m | Miss |
| Midday | 11–14 s | 25 m behind | 4/4 | 32.1 m | Alert |
| Rain | 3–6 s | 0 m | 1/4 | — | Withheld |

These are different four-second intervals from one path. The two injected directions have different optical errors and packet draws within those intervals. The contrast illustrates one miss and one detection. For paired detection rates in each direction use [the full study](metrics/anchor_depth.csv).

## How to read the replay

The camera view is a time-driven 2× crop of camera A. Brackets show its contribution to the selected pair after stereo lock. They disappear when that pair is absent. The estimate strip shows slant distance from camera A and horizontal speed from the latest scheduled 10 Hz stereo fit. Missing fits and the end of the estimation grid clear the values. The optical model uses a calibration trained on four other simulated aircraft seeds and the known sky preset.

Each blue cross on the north-up plot is one 1 Hz report minus its age-aligned optical position in local east and north metres. All camera estimates are centered at the origin. The ring marks 20 m. The decision uses the length of the **mean vector** of at least two valid pairs when the fourth scheduled report is due. Missing reports and missing camera matches appear as amber crosses in the test strip. The closing view in rain holds the result of the first test. The lost association is documented in the [acquisition audit](ACQUISITION_GAPS.md).

Use draw zero of the [shared timing study](PIXEL_CLOCK.md), scenario `same`. The age estimate from other turns is 450 ms. The simulated delay is 500 ms with up to 50 ms of jitter, noise and 15% random packet loss. Simulator direction sets the injected shift. No simulator coordinates select the optical track or determine its range. Changing the shift at the two window boundaries reproduces the respective unshifted, forward and backward study calls exactly. The script checks the three outcomes against the parent scorer across all 96 draws before rendering. This is offline playback with availability on the optical time grid. It does not simulate processing deadlines or diagnose a cause for an alert.

## Local reproduction

Supply the private v1 archives and original and expanded capture roots. Inputs are checked against archive and image fingerprints. Use a fresh local filename and a future UTC deadline. Add `--preview` for six stills. FFmpeg with libx264 encodes the full video.

```powershell
python -B -m unittest airwatch.test_offset_demo
python -B -m airwatch.offset_demo Results/anchor-depth.sqlite Results/pixel-clock.sqlite Results/grid-fit.sqlite Results/rotating-anchor.sqlite Results/original/pair Results/expanded/pair Results/offsets.mp4 --until YYYY-MM-DDTHH:MM:SS+00:00
```

The source captures, traces, video and associated records stay local.
