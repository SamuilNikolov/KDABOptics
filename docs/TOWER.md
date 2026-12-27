# MicaPlex virtual tower

On the [configured Windows workstation](SETUP.md), double-click `Tower.cmd` at the project root. The launcher starts the Unreal game offscreen, then opens a live viewport. Allow time for shaders and terrain on first use. The default uses local airport scenery. Close any existing KDAB simulation before starting it.

The automatic program alternates takeoffs and landings on 07L and 07R. It plays ten 18-second windows across five aircraft, then repeats. Each cut seeks all five simulated circuit tracks to the same scene time. Switch off Auto to let the whole fleet continue taxiing, flying patterns and landing without cuts.

Use `.\Tower.cmd --sky sea-breeze --pipeline` to run the [layered weather](TOWER_SKIES.md) with overlapping display and recognition. The optional worker starts recognition on the next frame while the main thread draws the previous one. The previous frame keeps its own timestamps, both images and label coordinates. There is at most one outstanding job. This adds one frame of preview latency. Leave off `--pipeline` for synchronous preview. Both modes copy just the first two sensor tiles, with the same resolution and optical settings. The live tower uses its existing classifier. The [cross-airport experiments](WEATHER_TRANSFER.md) are offline only.

| Control | Effect |
|---|---|
| Drag with the left mouse button | Look around from the rooftop. Manual steering turns Auto off. |
| Mouse wheel | Zoom the wide lens from 4 to 78 degrees. |
| Right click in the wide image | Point the fixed recognition lens at that bearing and restart its track history. |
| D | Toggle the full-resolution recognition view. Return to free look to steer. |
| Space | Pause or resume the simulated fleet. |
| N / R | Go to the next pass or restart this one with its original framing. |
| A | Toggle the automatic sequence. |
| C | Open the [cloud and lighting panel](TOWER_SKIES.md). Use 1–3 to choose a deck, drag sliders and press Enter to apply. |
| [ / ] | Step 15 minutes backward or forward in UTC within the selected day. |
| W | Cycle through eight weather presets. |
| L | Show or hide labels and the inset. |
| Esc or Q | Exit and release the local simulation. |

## What the overlay means

The pale rectangle marks the narrow lens when entirely visible. Its image is shown at bottom right. The main lens turns independently. Both cameras use the same nominal optical centre on the simulated 6 m mast at MicaPlex. The viewer maps detections between the two realized lens calibrations by bearing, without estimated range.

Green brackets show a released visual type. Amber **Unresolved** means a track is present but the evidence for typing has not passed the classifier checks. Track numbers are local to one uninterrupted calibration. Objects outside the narrow lens are not classified. Re-aim it and wait for new motion evidence. A blank image region cannot rule out traffic.

The director uses the existing [framing table](metrics/runway_arc.csv) to choose a camera and simulation time. The classifier receives only the fixed lens and its images and timestamps. It rejects streams containing aircraft truth. It never uses the selected aircraft name, an ADS-B location or the candidate label before release. This is a type recognition demonstration in preselected simulation windows. A displayed type can be wrong. No operational alert is issued.

## Command line

An offscreen local test produced 180 frames at 29.79 updates/s with median inference of 9.74 ms. The longer recording after revising the encoder delivered 400 frames at 13.56 updates/s with median inference of 29.06 ms. The 28.1 s demo used 448 held slots out of 843. These were separate workstation runs under varying load. The video frame rate is not a measure of live throughput. The clip shows a simulated A320neo departure and DA62 landing. Observed label counts are not an accuracy study.

```powershell
.\Tower.cmd --manual
.\Tower.cmd --sky three-decks
.\Tower.cmd --sky sunset
.\Tower.cmd --preset rain
.\Tower.cmd --model bundled
.\Tower.cmd --check
.\Tower.cmd --check --clip Results\TowerDemo.mp4
```

The default picks the five local Guarded 811 models if present, otherwise the three bundled ONNX models. The bundled classifier has different behaviour. Use `--model guarded` to require the local models. For Google Photorealistic 3D Tiles around the airport, configure [Cesium ion](SETUP.md) and opt in with `--hybrid`. Streaming can use account quota. The launcher keeps provider credits visible.

The short check uses local scenery, changes the wide camera angle and switches passes. It verifies a real camera pan, delivered views and at least one released label. With `--clip`, FFmpeg creates a longer MP4 using 30 playback slots per second of simulation time. The encoder holds previous frames across delivery gaps. Outputs must be new paths. The reported delivery rate includes tracking and display composition. Monitor refresh and user input latency require their own measurements.
