# Paired type transfer protocol

Use the image tracker and size veto from the [previous study](AGE_INTERVAL.md). Freeze the new tip estimator before evaluating the additional captures. This is a development test. The aircraft types, circuits, operator-selected framing, digital assets and weather presets are familiar. The nine combinations below were excluded from estimator tuning.

## Planned comparisons

- Render the DA42 and DA62 on final over 07R from eight seconds before touchdown through the following eight seconds. Give both aircraft the same cameras, 7° and 5° horizontal fields and approximately 250 m lateral separation. Use a B739 departure on 07L as an out-of-family test. Camera B on that departure sits 60 m higher, with an 11° field. Use daylight, cold front and backlight for each. Count all 480 scheduled slots including missed frames in every pass.
- Compare per-eye raw labels with the unchanged upper and strict size vetoes. Count correct, incorrect, withheld and unpaired detections. A veto cannot create a replacement label.
- Separately evaluate a two-camera, twin-specific classifier. The visual comparator emits a single class if there is at least one label and both eyes agree when both speak. The conditional branch requires recent visual evidence in the Diamond family and no contradictory labels. It compares metric box widths with the ends of two resolved wing edges. An independent aircraft identity is used only for evaluation, including a projection check for possible mismatches.
- Primary outcome for each twin is correct single decisions divided by 480, accompanied by wrong, withheld, missing and startup counts. Keep each weather condition and aircraft separate. A method that suppresses many correct predictions has a coverage cost. Any Diamond output on the jet is a classification failure. No automated deployment decision follows.
- Secondary motion comparison uses the original baseline and guarded optical fits with 1 Hz fresh and stale reports. Use the same timing intervals as before. Never count missing comparisons as clear.

## Tip estimator

Use the camera A track chosen from the first seven seconds and the unique B candidates from the original pairing rule. Estimate horizontal travel direction from at most 1.2 seconds of past stereo midpoints. Require at least 13 samples spanning half a second and estimated speed between 10 and 100 m/s. Approximate the wing axis as level and perpendicular to motion. For each eye project unit distances at the current midpoint and sample a 20 m by 4 m luminance patch at 12 pixels/m. Require at least 4 source pixels/m and projected transverse scale at least 90% of vertical scale.

For each half of the image, search for a shallow sloping ridge using absolute local contrast on the inner wing. Find the strongest contrast drop in the tip search band. Withhold if the two half-widths differ by more than 14 samples. This search assumes a light twin and cannot identify arbitrary aircraft. The old DA62 takeoff showed thin tips fading into the background. Compare raw tip width with a fixed 0.8 m total extension inspired by that takeoff. Apply the same extension to both types and all weather. Stress the measured width by ±2% before adding the extension. This sensitivity test does not rerender the images.

Use a 24-slot history, reset on a B identity change or gap above three slots. Require current measurements and at least 12 simultaneous paired widths. Require median box widths between 9 and 20 m, median extents within 0.55 m across the two cameras and mean extent within 0.45 m of a modeled span. No vote is held through an unavailable measurement. The tip filter has no future window, but the initial track selection uses the opening seven seconds and the upstream tracker may retain its own labels. Treat the overall replay as retrospective.

The classifier uses geometry and grayscale contrast for width. This does not establish livery independence. The upstream detector, texture contrast, lighting, flight pose, camera calibration and aircraft model all remain potential confounders.
