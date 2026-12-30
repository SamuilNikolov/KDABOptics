# A small jet can pass a width check intended for larger images

**The simulated A320neo spanned 39.4 to 50.6 pixels in the recorded view. Guarded estimated a width of 68.8 to 98.9 pixels.** The silhouette classifier's initial type check requires at least 60 pixels of estimated width. Even a perfect class score would fail that check at the projected airframe width. All 420 Guarded estimates passed its width requirement.

This is a retrospective measurement of [one development flight](NEW_FLIGHT_PILOT.md). It identifies how a small target qualified for classification. It does not determine why the classifier favored the DA42. Neither optical model, the track selection, the timing results nor the new trajectory experiment was changed.

[Measured extents](metrics/pilot_envelope.csv) · [Calculation](../airwatch/pilot_envelope.py) · [Decision rule](../airwatch/geometry.py) · [Checks](../airwatch/test_pilot_envelope.py)

## Measurements on the same exposures

The fixed 1,280 × 720 camera recorded a jet moving from approximately 3.23 to 2.40 km over the 420 exposures after track selection. We projected the source mesh at each realized position and attitude using the recorded calibration. The projected envelope is the smallest axis-aligned rectangle enclosing those projected vertices. The reference uses the static source geometry. Articulation, illumination, compression and the visibility of individual parts can affect the actual image outline.

| Median over the same 420 exposures | Reference | Guarded | Silhouette |
|---|---:|---:|---:|
| Width, pixels | 42.14 | 83.44 | 68.71 |
| Height, pixels | 15.28 | 20.33 | 17.93 |
| Ratio of box width to projected width | 1 | 1.94 | 1.63 |
| Box intersection divided by union | 1 | 0.392 | 0.503 |
| Distance from estimated anchor to projected origin, pixels | 0 | 2.98 | 5.45 |
| DA42 calls | — | 420 | 216 |
| Type withheld | — | 0 | 204 |

The ratio is computed per exposure before taking the median. Guarded had the smaller median point error and the larger width error. Position and extent therefore need separate checks. All 216 Silhouette DA42 calls had estimated widths of at least 63.8 pixels. The two profiles share images and the 420 measurements repeat one approach.

The [outline decision](../airwatch/geometry.py) uses the newest box width. At this resolution the width multiplier is one. The [crop sampler](../airwatch/refine.py) uses the estimated width to map an object into a fixed input window. A width error can therefore affect both eligibility and the sampled outline. The [paired crop experiment](PILOT_CROPS.md) tests that change before temporal averaging.

## A diagnostic with known range

We placed the source DA42 geometry at the simulated jet origin for a size check only. For a conservative upper bound take R as the maximum vertex distance from the local origin, f as the focal length in pixels, and Z and X as the forward and lateral components of the origin in camera coordinates. Let F and H be the forward and horizontal rows of the camera transform. At displacement v within the sphere the horizontal coordinate differs from the origin projection by

```text
f (H − X F / Z) · v / (Z + F · v).
```

For positive minimum depth, the full width is at most twice f R ‖H − X F / Z‖ divided by (Z − R ‖F‖). This follows by bounding the numerator and denominator separately. It permits arbitrary rotation of the static geometry. The source radius was 7.12 m. The resulting DA42 upper bound was 17.52 to 23.72 pixels across the approach. Even the smallest projected jet width exceeded the largest of these bounds.

The check assumes the simulator's independently known range. A monocular bearing does not provide that range. Using the ADS-B range under test to reject or choose an aircraft would compromise the intended independence. A biased estimated width could also reject a correct label, so this diagnostic is excluded from inference.

## Verification

The analysis verifies the original recording manifest and detector trace, selects the optical track before opening the reference records and retains the profile outputs unchanged. For all 420 poses, a second calculation projected all 32,260 A320neo and 13,910 DA42 source vertices using direct pinhole division. Their box coordinates agreed with the convex-hull projection to within 0.000001 pixel. The visible image boundary remains a separate measurement.

The first command checks the published table and decision boundary. The second requires the original private recording, optical trace and source meshes. Run from the repository root and choose unused output paths.

```powershell
python -B -m unittest airwatch.test_pilot_envelope
python -B -m airwatch.pilot_envelope Results/Pilot Results/detections.zlib Results/envelopes.npz Results/pilot_envelope.csv
```
