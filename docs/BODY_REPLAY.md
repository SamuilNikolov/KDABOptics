# A landing with a displaced position and changed body angles

The 16-second local replay follows a simulated 737-900 on final approach at Daytona Beach. It uses the existing light rain images, with a fixed editorial pan and a two-times enlargement of a 1280 × 720 camera. The 1920 × 1080 export contains 480 frames at 30 fps. The native image resolution limits recognition.

## What to watch

At seven seconds the simulated 5 Hz position feed moves 25 m to the camera's right. The simulator also adds 10° of heading, 6° of pitch and 5° of roll to the optional body telemetry. The image sequence stays unchanged. The bearing detector receives no reference identity. Aircraft classification comes from the stored optical analyzer. The video overlay uses the current camera exposure and the packets released through that exposure, with a fixed 250 ms hold for receiver decisions.

* The first step estimate was **26.49 m right and 2.71 m up**, or 3.09 m transverse vector error. The supporting camera exposure was at 7.85 s. The result became available at 8.10 s, 1.10 s after the simulated change. This timing excludes image processing and transport costs.
* The cyan trace is the individual signed rightward discrepancy. The first step panel retains the original [motion fit](MOTION_STREAM.md). The graph and the fitted step use different estimates. Gaps mean no usable association.
* From eight seconds onward 34 overlapping [five-report angle medians](POSE_STREAM.md) were available. Their medians were +8.39° heading, +5.72° pitch and +5.56° roll. These supplemental fields cannot be inferred from an ordinary position packet alone.
* Of 80 packets, 31 had unique links, 39 used historical support, four lacked a link and the final six were contested. All 70 linked packet observations matched the downstream simulator audit. The first step relied on the earlier link. Such an attribution remains provisional in real use.

This is a selected synthetic example, separate from [Attitude919](ATTITUDE_WEATHER.md). The verifier checks the original camera and optical receipts before rendering, and decodes the whole output. The [timeline](metrics/body_920/timeline.json) and [receipt](metrics/body_920/receipt.json) contain the per-packet results and file digests. The video stays local. To reproduce with the original caches, the research dependencies and FFmpeg, use a fresh destination.

```powershell
$r = 'Results/Recognition/weather'
python -m airwatch.body_film "$r" "$r/Body920"
```
