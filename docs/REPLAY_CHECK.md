# Two 16-second optical checks

Run the following from the repository root in the [Airwatch Python environment](RECOGNITION.md). The two small [input files](examples/synthetic_tracks) already contain the outputs of synthetic image analysis. The comparison runs locally without Unreal, camera equipment, model weights, network access or the original videos.

```sh
python -m airwatch.replay_check
```

The same consumer can write all decisions to standard output. Each line is a JSON object. Both examples use a 250 ms reordering buffer. The two clocks on each measurement give the time it describes and the later time its result was available.

```sh
python -m airwatch.unified_stream --events docs/examples/synthetic_tracks/squall.jsonl --id S04
python -m airwatch.unified_stream --events docs/examples/synthetic_tracks/heavy.jsonl --id A
```

### A320neo in a squall

At 4 s the simulated report moves 25 m north and 10 m up. The fast position rule first indicates a sustained discrepancy at 5.26 s. At that point [Joint5](JOINT_CHANGE.md) estimates an optical jump of +25.46 m right and +10.64 m up. Those camera axes differ from geographic north and vertical. The [movie and reference traces](EVIDENCE_PASS.md) show how the two-second rolling estimate settles more slowly. The check compares all 80 position packets and all 39 supported height estimates to those traces after processing the stream.

### DA42 in heavy rain

At 7 s the simulated report moves 150 m farther from the camera along the changing sightline. Its horizontal velocity also increases by 10 m/s along the direction of travel. Both channels have additional simulated noise. The Fast position rule gives no persistent alert. The three-report velocity comparisons disagree at the 2 m/s threshold in 30 of 68 comparable checks. The second distance estimate uses aircraft size derived from the optical model and can be biased if the selected type or pose is wrong.

Over 22 overlapping four-second intervals fully inside the intervention with both scales available, median [mean transverse discrepancies](CHORD_VELOCITY.md) are 1.03 m/s using reported range, 2.49 m/s using apparent wingspan and 0.16 m/s after allowing any distance. These intervals describe projected motion. They do not measure the injected along-travel speed directly. The two examples illustrate a problem and its limitations. Neither can determine what caused the report to disagree with the image.

## Rebuild locally from the original simulation

The exporter retains camera bearings, optical model and pose estimates, conditional geometry, 5 Hz reports, timestamps and delivery events. It preserves all candidates, uses an explicit field list and compares the complete consumer output before and after stripping unused fields. The squall input is checked against the original Evidence865 receipt. The DA42 input uses the signed seed-zero Heavy departure from Cadence836. Neither input contains the evaluation identity map or reference trajectory. The squall report carries supplemental model and attitude fields from the simulator.

```powershell
$r = "Results/Recognition/weather"
python -m airwatch.portable_observations "$r" "$r/NewReplayExamples"
python -m unittest airwatch.test_replay_check
```

## DA42 film

The local demonstration at `Results/Recognition/weather/Radial883/KDAB_DA42_Radial.mp4` uses native 1280 × 720 simulated imagery in a 1920 × 1080 layout with an enlarged target crop. Its display clock follows the release time of each frame. The position panel changes when the buffered packet is released. Both velocity traces use decision time, including the later frames needed to fit the angular rate. An interruption in comparable measurements leaves a gap in the traces. The graph shows the three-report comparison. The separate four-second results above come from the same stream.

```powershell
python -m airwatch.radial_film "$r" "$r/NewRadialFilm"
```

The encoder checks the displayed track against simulator identity after association, matches each exposure to the cached optical timeline and decodes all 480 output frames. It requires the local original NativePair811 and Cadence836 files and FFmpeg.

## 26-second update with the prospective comparison

The short film combines 8 seconds of each example at its original speed and 10 seconds of [analytical results](PASS_RESULTS.md). The two excerpts show the Fast position rule. The final chart compares Peak and Joint5 on separate simulated bearings with uninterrupted association. Its results include misses and use exposure time. Keep the video receiver clocks distinct from that time base.

```powershell
$r = "Results/Recognition/weather"
python -m airwatch.pass_film "$r" "$r/NewUpdate"
```

The builder verifies the two local movies against their receipts and audits Pass878 before reading the measurement counts. It checks all 780 output frames and saves a review sheet, chart and input and output digests next to the MP4.
