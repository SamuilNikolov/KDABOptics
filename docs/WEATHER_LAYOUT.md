# Balancing the KDAB weather recordings

The [complete grid results](WEATHER_RESULTS.md) now cover all 55 cells. The original plan and the separate acquisition cohorts are preserved below.

The original 29 long-baseline recordings include **29 of 55** view and weather combinations. The treatment groups split into two disconnected sets. None of the three views with sunset or layered clouds had a matching clear noon, backlit or rainy pass. Consequently, a pooled difference between the two sets can be caused entirely by the change in aircraft, path or optics.

[Original coverage and planned acquisition order](metrics/weather_layout.csv) · [Capture controller](../airwatch/coverage_grid.py) · [Matched model protocol](PAIRED_MODELS.md)

## Design before any extra captures

Keep the 11 named view configurations, including their nominal sightlines, fields of view and station separations. Cross each with all five sky recipes. These are **11 configurations**, not 11 independent flights. For example, raising camera B for the approach creates a second view configuration of the same simulated motion. The currently published baseline groups the recordings by configuration name. In particular, its `paths` field counts those names. Use the actual vehicle and circuit segment as a more conservative cluster when estimating uncertainty.

| Preset | Existing views | Missing views | Target views |
|---|---:|---:|---:|
| Backlight | 7 | 4 | 11 |
| Cold front with rain | 8 | 3 | 11 |
| Clear noon | 8 | 3 | 11 |
| Near sunset | 3 | 8 | 11 |
| Three cloud layers | 3 | 8 | 11 |

A deterministic ordering favors a new within-view contrast between previously disconnected weather presets. Next it favors the least represented aircraft and weather combinations, the sparsest skies and the sparsest views. Ties use configuration and weather names. No votes, tracking scores or errors enter the order. Rank zero marks original recordings. Positive ranks are **planned**, regardless of whether any new rendering has since completed. The first two new views would give at least one shared configuration for each of the ten pairwise weather contrasts.

Changing a recipe changes several things together, including lighting, precipitation, atmospheric transmission and exposure. The grid can estimate a within-view difference between two **recipes**. It cannot by itself isolate rain intensity or solar elevation. Some aircraft have more camera configurations than others. Report per-configuration paired differences and equal-weight aircraft summaries alongside the pooled counts.

## Collection and audit

Record one view at a time from the same deterministic simulation timeline at 30 Hz for 16 s per camera. Use the local offscreen project at 1280 × 720 without streaming city tiles. No flight identifiers or trajectory truth enter the detector. Validate every pair against the declared lens angles, centers, clouds, solar position, fog and precipitation. Check both frame indexes against the encoded stream sizes, require 90% coverage per eye, and require a common opening frame. Match available slots exactly. No interpolation between missing frames is allowed.

The initial design has a single render per configuration. The per-pair manifest in the later model comparison records exact input hashes. The capture controller records the plan, controller hashes, local project descriptor and compiled module hashes. It does not certify that all content assets, drivers or the host system were unchanged since the original cohort. Report original and newly captured cohorts separately. Repeating a fixed path on a new day with changed code is a drift control, not an independent aircraft.

A follow-up should replicate the same configuration with distinct independently recorded sensor noise and new trajectory variants. Reserve whole aircraft passages for evaluation. Keep lens changes paired on the same underlying motion. The existing DA42 and DA62 twin configurations share a 7° / 5° lens choice. The Cessna configuration uses 6° / 5°. The current grid alone cannot rule out recognition shortcuts based on scale or field of view.

## Reproduction

Use the directory of original complete paired takes. The plan command reads the recorded camera metadata and frame indexes and does not launch the player. Organize any new captures under a separate local results root. The optional collection command needs the built Windows project and the existing local offscreen testbed. Choose a UTC deadline in the future. The controller stops admitting new pairs with 14 minutes left and checks available storage before each pair.

```powershell
python -B -m unittest airwatch.test_coverage_grid
python -B -m airwatch.coverage_grid Results/PixelPair/pair --plan Results/layout.csv
$end = (Get-Date).ToUniversalTime().AddHours(2).ToString("o")
python -B -m airwatch.coverage_grid Results/PixelPair/pair --collect Results/NewWeather --limit 1 --until $end
```

A file called `STOP` in the new results root prevents further acquisition. Existing complete pairs are checked and skipped on a repeat invocation with the same plan. An incomplete directory stops the run so the failure can be inspected. Never mix failed attempts into the scored cohort.

## Matched comparison protocol

All 26 additional pairs completed. Their camera metadata, weather and image indexes passed the acquisition checks. They contain **12,375 common exposures** across the two stations, ranging from 449 to 480 per pair. Together with the original 13,872 common exposures the full grid holds 26,247 paired inputs. All 55 planned configurations and weather combinations are present. The two cohorts remain separately identifiable.

Use the new acquisition as its own cohort. Re-run the same two profiles in alternating order on its 26 inputs. Match each acquisition cohort against the plan and reject unlisted, repeated or misplaced cells. Before measuring a difference, compare hashes of the registered camera geometry and sensor configuration, the full position and velocity truth series and the input perturbations for all 256 draws. Allow automatic exposure to change. Require the same analyses, inference software and model hashes in both cohorts. The ordered input list differs between cohorts by construction. Check the image digest within each paired model run.

Report all 12 whole seconds from 3 to 14 per recording, including missing positions and withheld type calls. For each of ten pairs of weather recipes, compare only measurements of the same aircraft configuration at the same time. Compare position, vertical and speed errors on the common supported set. Count lost and newly acquired positions separately. Count a correct type only with optical support. Compare 1 Hz decisions by matched draw, including unavailable cases. Repeat the calculation by original or new acquisition and by camera configuration. Report both simple rates and a separate mean giving each of the five aircraft types equal weight. The latter gives each configuration within a type equal weight.

A sky comparison can also cross an acquisition boundary. The contrast summary records how many camera configurations changed acquisition cohort. For example, a comparison of a previously unconnected pair of weather groups necessarily uses some different acquisition runs. The protocol cannot remove all content drift or identify the independent effect of a single weather variable.

```powershell
$pairs = Get-ChildItem Results/NewWeather/pair -Directory | Sort-Object Name | Select-Object -ExpandProperty FullName
python -B -m airwatch.paired_models Results/WeatherModels @pairs
python -B -m airwatch.paired_store Results/WeatherModels Results/weather.sqlite
python -B -m airwatch.sky_crossover Results/paired.sqlite Results/weather.sqlite Results/grid.sqlite Results/weather_grid
python -B -m unittest airwatch.test_sky_crossover
```

The [comparison program](../airwatch/sky_crossover.py) stores the local dataset as version 1. The combination of `cohort` and `take_id` always identifies a source take. Use the `optical` view for the full 131 query times with status, signed errors and classification. Use the `radio` view for the 256 timing histories per take, including unsupported outcomes. Pair within a model by configuration and tick or draw. Pair across models by configuration, weather and tick or draw. Source metadata retains each database digest and model provenance. Keep images, private identifiers, per-take measurements and databases local.
