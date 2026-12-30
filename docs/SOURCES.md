# Data, model provenance and sharing

The repository includes project code, a ready-to-load local scene, source meshes, recorded measurements and selected reference images. The [paper evidence package](PAPER_EVIDENCE.md) uses aggregate tables for public reproduction of its figures. Raw session records and detector traces for those studies remain private. Access to the repository does not grant a blanket license to its contents. No new open-source license has been selected for the project's original code.

## Scene and location

| Component | Provenance and limits |
| --- | --- |
| Terrain and imagery | USGS National Map and 3DEP. The [inner footprint](../Data/USGS/provenance.json) and [outer context](../Data/USGS/context.json) record the requests used for the local scene. The field is a reconstruction. Dates and runway surfaces can differ from current conditions. |
| Roof and district | [2018 Volusia lidar](../Data/Lidar/district.json), with original point inputs in the optional lidar release archive. Roof height is a class-6 return estimate. The mast, fixtures, vegetation, facades and some obstructions are modeled. |
| MicaPlex | Earlier location work references way 711549853, © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). See the [historical mount](../SourceAssets/Prepared/MicaPlex_Camera.json) and [actual simulated exposures](metrics/camera_records.json) for differing heights. |
| Airfield | Approximate geometry based on published airport data and local imagery. [Runway source notes](../REFERENCE.md#sources-and-limitations) describe the widths, displaced threshold and marked surfaces. |
| Streamed city | Google Photorealistic 3D Tiles via Cesium ion, asset 2275207. Use your own account and access rights. No downloaded Google tileset, cache database or ion credential is included. Keep visible provider credits on rendered imagery. |
| Runtime | Unreal Engine and Cesium for Unreal are installed separately. Neither the engine nor the vendor plugin binaries are bundled. |

## Aircraft

FlightGear-derived sources and adaptations live under [SourceAssets](../SourceAssets). The original [source manifest](../SourceAssets/FlightGear/source_manifest.json) records upstream projects and asset paths. Some revisions are branch names, so a future download can differ. Preserve the committed meshes for repeatable testing.

| Simulator ID | Asset lineage and notices |
| --- | --- |
| C172P | [Cessna 172P files](../SourceAssets/Fleet/C172P), [license](../SourceAssets/Fleet/C172P/LICENSE), [additional notices](../SourceAssets/Fleet/C172P/README.txt) |
| DA42 | [DA42VI proxy](../SourceAssets/Fleet/DA42VI), [license](../SourceAssets/Fleet/DA42VI/LICENSE) |
| DA62 | [Diamond files](../SourceAssets/Fleet/DA52_DA62), [author notice](../SourceAssets/Fleet/DA52_DA62/DA62-set.xml), [license](../SourceAssets/Fleet/DA52_DA62/LICENSE), [DA52 substitution](../Data/DA52_provenance.json) |
| A320neo | [A32X-derived exterior](../SourceAssets/Fleet/A320neo), [license](../SourceAssets/Fleet/A320neo/LICENSE) |
| B739 | [737-900ER files](../SourceAssets/Fleet/B737_900ER), [license](../SourceAssets/Fleet/B737_900ER/LICENSE) |

The [adaptation manifest](../SourceAssets/Fleet/corrected_models_manifest.json) records source extents and geometry information. The simulated aircraft use adapted geometry, materials, articulated surfaces and illustrative paint. Airline and academy markings do not indicate affiliation or a verified fleet assignment.

## Before sharing

* Retain source notices, attribution and the terms attached to each component. Check any source-distribution requirements before delivering builds or modified models outside the project.
* Review [Cesium's setup notes](https://cesium.com/learn/unreal/unreal-photorealistic-3d-tiles/) and [Google Maps attribution guidance](https://developers.google.com/maps/documentation/tile/policies) for the imagery you intend to use. Keep rendered credits intact.
* Keep `Results/`, `dist/`, engine-generated settings, log output, caches and local credentials out of Git. Never commit a project access token. Check staged filenames and changes before every push.
* Preserve simulation labels. The footage contains synthetic air traffic and cannot establish real aircraft identity, operational behavior or physical camera accuracy.
