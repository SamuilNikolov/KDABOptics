# A320neo optical discrepancy replay

**One synthetic departure, 16 seconds.** The MicaPlex camera observes the same aircraft throughout. Only the simulated S04 report changes. From 4 to 12 seconds it moves 25 m north and 10 m up. The [single-camera stream](TRACK_STREAM.md) receives recorded camera observations and 5 Hz simulated reports with a 250 ms buffer. There is no extra position noise in this illustration. The estimator still assumes correlated 3 m noise. The transport is simulated, and the detector has already run.

| Receiver clock | What happened |
|---|---|
| 4.26 s | The displaced report became available. Its image projection moved off the aircraft. |
| 5.26 s | The Fast policy raised a sustained spatial mismatch, 1.26 s after the shift began. |
| 11.30 s | The first six-second height estimate supported entirely by shifted reports became available. |
| 12.26 s | Original coordinates returned. The two-second comparison still included shifted reports. |
| 13.26 s | The alert cleared. The longer height window still contained a mixture of both periods. |

The [position trace](metrics/evidence_865/position.csv) contains all 80 reports. After the two-second transition, the 30 remaining shifted reports had a median true displacement **across the sightline** of 25.82 m. The median estimate was 26.09 m, with a median absolute difference of 0.27 m. The true value is the instantaneous transverse projection of the injected vector. The estimate averages the preceding two seconds. This error describes one favorable pass and does not measure absolute 3D localization accuracy.

The [height trace](metrics/evidence_865/height.csv) contains 39 estimates. The ten overlapping windows wholly inside the shift had a median of +9.88 m. All ten resolved a positive direction under a 50 m ground error allowance, and none did at 500 m. All 31 report associations in each of those ten windows relied on the historical track. The simulator confirmed the comparison anchors **after** the estimates were computed. A real observer would still need to justify continuity. The separate [apparent-span estimate](SPAN_COMPONENTS.md) had a median of +9.49 m in the same ten windows.

## Reading the movie

The main frame shows the latest released optical exposure. The inset shows the actual pixels for the latest compared packet, enlarged 1.8 times. Teal corners indicate the image anchor, a white cross marks the projected simulator reference and a gold diamond marks the projected report. They share the same exposure time in the inset. The marker refers to the simulated vehicle reference point, which can sit below the fuselage. The camera image is 1280 × 720 inside a 1920 × 1080 presentation.

The graph advances on the receiver clock. Both the true shift and the estimate update when the decision is released. The blue line is the Fast policy's lower bound, conditional on its timing and error model. An alert requires persistence. The display starts at the first camera release, 0.26 s into the simulation. Neither this replay nor a discrepancy by itself identifies a particular cause.

## Reproduction

The [receipt](metrics/evidence_865/manifest.json) binds the simulated transport events, original video, comparison outputs and timeline. Run the numerical check from the project root with the standard library. Regenerating the video requires the existing local recordings, Python research environment and FFmpeg. The export command checks every decoded frame and repeats both comparisons before writing the tables. Use fresh output directories.

```powershell
python -m airwatch.check_evidence_pass
$r = "Results/Recognition/weather"
python -m airwatch.evidence_film "$r" "$r/Evidence865"
python -m airwatch.evidence_archive "$r" "$r/Evidence865" --publish "$r/Evidence865Tables"
```

Local movie location is `Results/Recognition/weather/Evidence865/KDAB_Optical_Check.mp4`. The footage and cached inputs stay outside version control.
