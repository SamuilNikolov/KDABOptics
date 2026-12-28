# What if the displacement starts before the first image?

**The change test can miss an entire displaced pass.** With a +40 m radio offset starting at the first observation, it gave zero correct directions in 2,262 usable short-pair histories. Introducing exactly the same offset after eight seconds gave 2,195 correct directions. A new absolute comparison recovered 2,259 in either case with a simulated, independently bounded camera clock and position epoch. Without those timing measurements it recovered only 222.

The strongest result also depends on knowing where the cameras are. Moving both assumed camera locations forward 40 m caused 2,262 false directions with a healthy radio. Giving the radio the same error made 2,259 comparisons appear inside the band. This is a **relative consistency check**. Agreement cannot certify either system.

[Optical errors](metrics/persistent_optics.csv) · [Timing comparisons](metrics/persistent_radio.csv) · [Control surveys](metrics/persistent_survey.csv) · [Timing failure tests](ABSOLUTE_CLOCK.md) · [Implementation](../airwatch/persistent_trials.py)

## Compare the two questions

The [earlier comparison](AGE_PROVENANCE.md) estimates how much the signed difference **changed** from an early window. At constant speed, dividing a persistent offset by speed and then subtracting the early value cancels it. With varying estimated speed, even the sign can mislead. In the +40 m case, interpreting the change as absolute displacement would give **153 opposite directions**. This remains a useful change statistic when the early state is trustworthy.

The new [absolute estimator](../airwatch/absolute_gap.py) uses the optical station and velocity at the exposure, with an elapsed-time range established independently of the aircraft trajectory. For each sample,

```text
d = reported station − optical station at exposure
T = exposure time − reported position epoch
gap = d + optical forward speed × T
```

Positive means the report is ahead along the runway. At 70 m/s a position 0.6 s old should be 42 m behind the camera estimate. With that elapsed time, a raw −42 m residual becomes zero. Negative times are possible when the image precedes the position measurement. A reception timestamp alone cannot supply T.

For each window take the median of the lower estimates and the median of the upper estimates. Use the same three-sample minimum in **both** windows for all methods. A lower endpoint of at least +20 m gives ahead, an upper endpoint of at most −20 m gives behind, and a range strictly within those limits gives inside. A range across a boundary stays unresolved. A missing window withholds the result. The intervals describe assumed timing uncertainty with a local constant-speed approximation. They omit acceleration, model errors, report noise and optical uncertainty unless separately allowed. They are not confidence intervals.

## Matched 1 Hz experiment

Replay the [simultaneous 28.28 m pair](LIVE_PAIR.md) and [registered second view](MOVING_REPLAY.md) with the [same association and timing protocol](POSE_CONFOUNDS.md). Each take supplies detector outputs from simulated imagery. No new images are rendered here. The tracker chooses a moving target before seeing any radio information. Simulator labels enter the subsequent support audit and scoring. The comparison assumes the report belongs to that target. We did not measure real-time scheduling or false assignments to another transmitter.

For each take, 256 ten-report histories use snapshot seconds 2–6 and 10–14 with ±8 ms jitter, 15% independent loss, a common ±0.5 s image-query offset rounded to a 0.1 s grid and correlated 3 m coordinate noise. Position ages are uniform from 0 to 800 ms. Require three usable forward speeds of at least 8 m/s in each window. The 20 simultaneous takes produced 2,262 usable histories out of 5,120 scheduled, with support on 16 takes. The 29 registered takes produced 4,090 of 7,424 on 18 takes. The remaining histories lacked coverage. Draws repeat across recordings of the same target. These are repeated simulations on a few paths, not independent flights.

- **Change** uses the earlier difference statistic with shared clock bias up to ±300 ms and independent ±50 ms tag jitter. Its target is different. The other rows report an absolute result.
- **Unlinked** allows T anywhere from −0.55 to +1.35 s using just the simulated query and age limits. Even these limits require external evidence in the field.
- **Camera only** measures frame minus snapshot time to ±20 ms. Age is still anywhere in 0–800 ms.
- **Paired** adds a hypothetical position age measured to ±50 ms to that frame reading. The combined half-width is 70 ms. The simulation checks that every true elapsed time falls inside the declared bounds. No clock is fitted to the observed discrepancy.
- **Sustained** takes the outer range spanning both paired windows. A direction requires both to support the same sign beyond the threshold. This is intentionally insensitive to a late onset.
- **Padded** expands each end of the paired late interval by 10 m. This sensitivity check supplies no calibrated error guarantee.

| Short pair, nominal cameras | False directions at zero | Inside at zero | Unresolved at zero | Correct full −40 m | Correct full +40 m | Correct late −40 m | Correct late +40 m |
|---|---:|---:|---:|---:|---:|---:|---:|
| Change | 3 | 2,170 | 89 | 4 | 0 | 2,237 | 2,195 |
| Unlinked | 0 | 0 | 2,262 | 674 | 222 | 674 | 222 |
| Camera only | 0 | 1,401 | 861 | 2,169 | 1,488 | 2,169 | 1,488 |
| Paired | 0 | 2,259 | 3 | 2,262 | 2,259 | 2,262 | 2,259 |
| Sustained | 0 | 2,259 | 3 | 2,262 | 2,259 | 0 | 0 |
| Padded | 0 | 1,899 | 363 | 2,258 | 1,903 | 2,258 | 1,903 |

For paired +40 m this is **99.9% of usable histories and 44.1% of all scheduled histories**. Direction is easier than magnitude. Only 1,899 of 2,262 paired intervals fit entirely inside the true late shift ±10 m. The registered group had 4,061 inside and 29 unresolved with zero shift. It returned 4,061 correct full −40 m directions, 4,090 correct +40 m directions and 3,405 intervals entirely within ±10 m of the true shift. Neither group establishes performance on a new airport, camera or aircraft. The radio table includes ±120 m cases, opposite signs, the number of contributing takes, and `precise_late` against the absolute late shift even for the change diagnostic.

## Camera errors present throughout the pass

Change the assumed geometry before acquisition and retain it at every subsequent fit. Rerun matching, selection and velocity fitting using the same detections. Sample positions at integer seconds 3–14. The column headed **Large but inside** counts unshifted histories in which the median absolute along error on usable late exposures exceeds 20 m yet the change statistic stays inside. Exposure epochs can differ from the integer position samples.

| Assumed geometry, short pair | Positions over 20 m / supported | Usable histories | Large but inside / large | False change | False paired absolute |
|---|---:|---:|---:|---:|---:|
| Nominal | 0 / 180 | 2,262 | 5 / 5 | 3 | 0 |
| B yaw −0.02° | 152 / 184 | 2,513 | 1,847 / 2,037 | 245 | 1,718 |
| Baseline −0.5 m | 158 / 182 | 2,269 | 1,773 / 2,123 | 153 | 1,855 |
| Baseline +0.5 m and yaw +0.02° | 162 / 162 | 1,292 | 364 / 1,292 | 641 | 1,282 |
| Both centers +40 m along runway | 180 / 180 | 2,262 | 1,741 / 2,262 | 259 | 2,262 |

The tables also include each opposite sign and a small joint error of −0.05 m and −0.002°. Changes in geometry can affect which positions are returned. The registered set used a different baseline and different takes. Its nominal median absolute along error was 1.705 m versus 3.946 m here. These groups cannot isolate the effect of baseline length.

## What if the survey shares the error?

Use two independently perturbed sets of 12 [control marks](SURVEY_GATE.md) per camera. Test both sets on both cameras, retaining the entire take only when every check passes. The optional [mount check](TEMPLATE_CHALLENGE.md#independent-optical-center) adds a center measurement with noise uniform inside a 3 cm ball, a declared 3 cm error radius and a 10 cm acceptance limit. This is a veto without refitting. These marks are generated correspondences, so no real image feature detection is being scored.

Each external control frame repeats 0%, 50%, 90% or 100% of the assumed translation and yaw. Each camera's landmarks are expressed in its own perturbed survey frame. Sharing is a fraction of a specific rigid error, not a statistical correlation. At full sharing a camera and its own reference points move together and preserve their projections. The center reference then also shares the error.

For −0.02° yaw on the short pair the joint check accepted 0, 0, 11 and 20 of the 20 takes respectively. At 90% sharing, **639 of 1,325** remaining healthy histories gave a false direction. At full sharing, all 1,718 false directions returned. Both checks accepted every nominal take. The common +40 m origin error was rejected up to 90% sharing, then passed all 20 takes at 100%. A repeat survey derived from the same mistaken coordinates can agree perfectly. Use separately established control positions, camera centers, frame times and position times. The [real online clip](FLIGHT_RESEARCH.md) lacks this evidence.

## Reproduction

The public checks need only Python. The estimators require NumPy. Use one pre-associated track per CSV, one row per distinct report and strictly increasing local snapshot times. Missing reports may be omitted. Input values below are illustrative.

```csv
sample,snapshot_s,report_minus_camera_m,forward_mps,elapsed_min_s,elapsed_max_s
a,2,-42,70,0.53,0.67
b,3,-42,70,0.53,0.67
c,4,-42,70,0.53,0.67
d,10,-2,70,0.53,0.67
e,11,-2,70,0.53,0.67
f,12,-2,70,0.53,0.67
```

Save the example as `sample.csv`. Expect early inside, late ahead and sustained unresolved. Snapshot windows are [1.3, 6.7) and [9.3, 14.7) s. Run from the repository root.

```powershell
python -B airwatch/check_absolute_gap.py
python -B -m unittest airwatch.test_absolute_gap
python -B -m airwatch.absolute_gap sample.csv
```

Regeneration additionally requires the [local replay inputs](MOVING_REPLAY.md#reproduction) and a fresh prefix. Use the 20 simultaneous records and 29 registered motion records.

```powershell
$sets = Get-ChildItem Results/LivePairs,Results/MotionRun -Directory | Sort-Object FullName | Select-Object -ExpandProperty FullName
python -B -m airwatch.persistent_trials Results/fullpass @sets
```
