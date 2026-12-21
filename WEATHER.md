# KDAB · Visual weather studio

[Download the recorded gallery](https://github.com/SamuilNikolov/KDABOptics/releases/tag/v1.0.0) · [Build the project](docs/SETUP.md)

[Use Google Photorealistic 3D Tiles and the paired inspection lenses](HYBRID.md)

Run from the KDABOptics folder in PowerShell, with just one instance of the project at a time.

## Hybrid weather trials

Use one command at a time. The first starts a rainy departure seven seconds before the reference frame. The second starts the live ring at 20:30 UTC under broken patches of cloud. Both stream Google Photorealistic 3D Tiles via Cesium and count toward the existing account quota.

```powershell
.\MicaPlex.ps1 -Realistic -Aircraft B739 -Autoplay -Weather rain -Hour 18 -PrimaryField 6 -ContextField 20
.\MicaPlex.ps1 -Realistic -Ring -Projection equisolid -Sensor 1:1 -Field 190 -Fit width -Tilt 12
```

Use **W** to cycle weather or **[** and **]** for the sun. The enhanced profile adds precipitation-dependent surface shading, a 2 ms droplet exposure, a softer lens edge and revised skylight and haze. Wet ground is an appearance model. Water depth, drainage and snow accumulation are outside this simulation. Add `-PreviewSettings` to check settings offline. See the [camera guide](HYBRID.md) for sensor formats and key bindings.

## Older local viewer

```powershell
python weather_studio.py view --panel --seconds 600
```

This starts the local Unreal 5.6 scene and the six MicaPlex views with a 12 cm mounting radius, the enhanced Cesium tiles, the parked fleet and five aircraft flying their circuits. No image recognition, tracking or reports run in this viewer. The first launch may take a minute. The default lens is a 135° equidistant fisheye angled up 12°. Use `--field 190` for more overlap. Use `--cube 1536` for denser source views, at higher rendering cost.

## Controls

Use the keys while the MicaPlex image has focus. The weather sliders apply after a short pause. Allow time for the cloud layer and skylight to settle. With six independent views each change refreshes multiple background captures.

| Key | Action |
|---|---|
| 1–6 or 0 | Select one camera or see the full array |
| W | Cycle clear, scattered, overcast, fog, rain, storm, snow and haze |
| [ or ] | Move the sun back or forward 30 minutes UTC |
| F | Cycle 105°, 120°, 135°, 140°, 150°, 165°, 190° and 210° |
| S | Save an unannotated six-camera PNG under Results/WeatherStudio |
| Esc or Q | End the session |

The sliders use UTC minutes after midnight, cloud material coverage, density ×100, layer base and thickness in metres, fog density ×1000, precipitation strengths in percent, sunlight transmission in percent and skylight factor ×100. Wind controls use a 30-point offset. Set both to 30 for calm. At 34 east and 28 north the particles move 4 m/s east and 2 m/s south. Preset changes reset these weather settings. Explicit command-line overrides for sun direction, lux and exposure take precedence over automatic time and brightness.

## Change the running scene

Use a second terminal. Each preset restores its defaults and applies the overrides in that command. UTC is deliberate so switching the host timezone cannot change the result. The default date is June 21, 2026.

```powershell
python weather_studio.py set --preset scattered --day 2026-06-21 --hour 23.55
python weather_studio.py set --preset rain --rain 0.35 --east-mps 4 --north-mps -2 --base-m 850 --fog-density 0.032
python weather_studio.py set --preset snow --snow 0.45 --coverage 0.7 --field 150
python weather_studio.py set --preset clear --hour 17
```

For finer control use `--density`, `--thickness-m`, `--transmission`, `--sky-factor`, `--sun-azimuth`, `--sun-elevation`, `--sun-lux` and `--ev`. Run `python weather_studio.py set --help`. External settings do not reposition the viewer sliders. A later local preset or slider change can supersede them.

The local endpoint accepts POST requests to `http://127.0.0.1:49009/v1/environment` with JSON such as the following.

```json
{"preset":"storm","day":"2026-06-21","hour":19.25,"rain":0.7,"snow":0,"east_mps":7,"north_mps":-1,"field":135}
```

The studio validates the complete request before sending individual updates to the simulator. A 202 response acknowledges submission. Check `GET /v1/observed` for actual state. Raw precipitation is a separate top-level field there. The existing local MCP adapter supports set_weather, set_clouds and set_precipitation with id site and increasing timestamps in seconds. The precipitation packet takes rain and snow from 0 to 1 and east_mps and north_mps from −30 to 30. Set both amounts to zero to stop precipitation. The general rig, aircraft pose and replay controls are also available.

## Rendering limits

The sun follows an approximate geometric solar calculation for the MicaPlex coordinates. Illuminance, fog, storm exposure and cloud coverage are artistic controls. Cloud coverage is a material parameter. The environment layer is cached between changes. Wind moves precipitation, not the cloud layer or aircraft.

Rain and snow are moving, shared 3D foreground samples in Unreal's optical shader. They use individual sensor positions and directions, wind, approximate streak exposure and a limited foreground depth check. They appear in the six optical outputs. They do not populate the free editor viewport. The particles run on elapsed time even with the aircraft paused. There is no accumulation, pavement wetness, lens water, lightning or surveyed night lighting. Baked daytime textures and shadows limit realism in low light. Snow at KDAB is a synthetic stress case.

For a fresh offscreen review, run `python weather_studio.py review` followed by `python weather_gallery.py`. This replaces the ten review atlases and settings. The two sheets show horizon crops from the same replay moment. Full PNGs preserve all six views. The short timing measurements in the JSON files are diagnostics only.
