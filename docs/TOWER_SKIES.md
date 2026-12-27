# MicaPlex tower skies

Run `.\build.ps1` after updating the project. On a [configured workstation](SETUP.md), start `.\Tower.cmd --sky coastal` for a broken three-layer sky or `.\Tower.cmd --sky sunset` for glare near the departure bearing. No additional downloads, material generation or streaming are required. These controls affect the [tower viewer](TOWER.md) and its optical input. The Unreal Editor perspective view does not display the sensor shader.

## Change weather without moving the camera

1. Press **Space** to freeze the flight if you want a matched comparison. Press **C** to edit the sky. **P** cycles presets.
2. Pick **1**, **2** or **3** and drag the sliders. **+** adds a layer above the stack and **−** removes the selected layer. Set all coverages to zero for clear air.
3. Adjust UTC, sunlight, sun temperature, exposure, haze and red or blue gain. **T** switches to rain, snow and wind. Use **S** to save the draft to `Results/TowerSkies`.
4. **Enter** applies all edits, clears tracking history and waits for the updated camera view. **C** or **Esc** discards the draft. Outside the panel, **[** and **]** step 15 minutes within the UTC day and **W** switches to the original weather presets.

The panel opens on three layers if no custom profile is active. To change the date, edit the saved JSON day in YYYY-MM-DD format. Use `.\Tower.cmd --sky-file Results\TowerSkies\your-file.json` to restore a saved profile. `.\Tower.cmd --sky sunset --preview-sky` prints the parameters without launching the renderer.

## What the numbers mean

| Control | Range | Effect |
|---|---|---|
| Base | 150–10,000 m | Height in the local simulation frame |
| Depth | 100–7,500 m | Vertical extent above that base |
| Coverage | 0–1 | Threshold for the procedural noise field. Visible area depends on view direction and occlusion |
| Density | 0.01–3 | Extinction strength through the layer |
| Scale | 200–16,000 m | Horizontal feature size |
| Billow | 0–1 | Profile from elongated sheets to taller, more rounded masses |
| Sun | 1,700–12,000 K | Color temperature of direct sunlight |
| EV offset | −4 to +4 | A positive offset darkens both images |
| Rain and snow | 0–1 each | Relative intensity, without physical precipitation-rate calibration |
| East and north | −30 to +30 m/s | Shared horizontal velocity for all layers and particles |

Each complete layer contains `base_m`, `thickness_m`, `coverage`, `density`, `scale_m` and `billow`. List one to three layers in ascending order without overlap. The loopback bridge accepts a `clouds/site` update with an increasing `t` and a `layers` array, or the original four flat controls. Weather accepts optional `sun_kelvin`. Use a single weather controller during a tower session, because the director waits for matching packet timestamps. Color gains apply in the Python viewer to both the classifier input and the displayed frames. They do not change the raw Unreal stream.

## Rendering and verification

[CloudBands.ush](../Sim/Shaders/CloudBands.ush) integrates density along calibrated viewing rays before the film response. Both cameras sample the same world coordinates. The shader uses scene and moving-aircraft depth, a bounded integration distance, a shared wind displacement and an approximate sun-facing shadow sample. The old single-layer mode still uses Unreal's stock cloud component. The local tower now uses diffuse weather compensation and a 2 ms particle exposure.

This is a local, upward-looking approximation for a fixed rooftop. The renderer fades the effect near the horizon. It has no independent wind per layer, physical cloud evolution, precipitation accumulation, storm dynamics or spatial cloud shadows on the ground. Individual clouds can look soft, and distant thin layers can show banding. A layer can be completely concealed by a lower one. Coverage, haze and color are visual controls. They have not been calibrated against real MicaPlex footage.

Run these from the project root with a fresh output directory and no other running tower.

```powershell
python -B -m unittest airwatch.test_tower_weather airwatch.test_tower
python -B tower_survey.py Results/SkySurvey --profiles high-noon low-only two-decks three-decks backlight sunset cold-front stock
```

The offscreen survey checks the returned settings and fixed replay time, and saves paired 1280 × 720 views with 66° and 6.5° fields of view. All eight captures returned 941.154292 s. In the wide image, 3.35% of pixels in rows 15–434 changed by more than ten gray levels between low-only and two-decks. The corresponding change from two to three decks was 4.23%. These are absolute differences of OpenCV BGR-to-grayscale images over all columns. The two-deck profile uses low and high layers. The three-deck profile adds the middle layer. The procedural pattern also depends on stack order. This check demonstrates a visible change, without measuring physical accuracy or aircraft recognition.

A second survey selected coastal, sunset, cold-front, coastal and stock. Returning to coastal reproduced both images byte for byte after decoding at the same simulation time. This is a local repeatability check. Particle timing and GPU differences can affect other runs.

The local `--sky three-decks --check --clip` demonstration delivered 896 frames at 30.79 updates/s with median Guarded 811 inference of 12.41 ms. The encoder held the previous image in 108 of 842 playback slots. The two preselected windows were an A320neo departure and a DA62 landing. Their released labels are a functionality check, without an independently scored accuracy denominator. See the [real recordings](REAL_PASSES.md) for the separate transfer evaluation.

Under `--sky sunset`, the same program delivered 729 frames at 25.13 updates/s with median inference of 15.12 ms and 214 held slots out of 841. The sun was about 1.41° above the horizon. The tracker produced 354 A320neo labels and 15 DA42 labels but no DA62 label. The three-deck run produced 522 A320neo and 346 DA62 labels. More than one aircraft can enter the frame. These counts alone cannot attribute each label to an airframe. In the sunset landing view there are multiple unresolved tracks. The two runs also had different system load. Do not infer a frame-rate penalty caused by lighting alone.

The cold-front replay delivered 923 frames at 31.63 updates/s with median inference of 12.32 ms and 107 held slots out of 841. Track 02 on the departure was labeled B739 near 6.8 seconds and switched to A320neo by 9.3 seconds. Across both windows the recognizer returned B739 118 times, A320neo 220 times and DA62 362 times. Consecutive labels repeat evidence. They cannot be treated as independent aircraft observations. Inspect track stability and time to the first correct label alongside any future accuracy metric.
