# Planning the next validation

This is a development checklist. No prospective results are reported here. The protocol and implementation must be frozen together before any reserved stations or new noise draws are used.

## Primary question

Given one optical track already associated with a report stream, what discrepancy can be detected, how soon and with what error? Preserve the distinction between the image-derived measurement and its association with a reported identifier. An unexplained discrepancy cannot by itself diagnose a receiver fault, interference, bad metadata, poor calibration or malicious intent. Missing fixes and silence are separate observations.

| Test | Needed before a new evaluation |
|---|---|
| Sustained position shift | Freeze both the threshold policy and decision clock after comparing short-memory recovery against long false-response exposure. Keep along-ray controls. |
| Slow displacement | Preserve constant offsets, timing-only effects and changes in timing as nuisance controls. Evaluate signed growth and delay separately from first threshold crossing. |
| Height and depth | State the horizontal or span error allowance. Include invalid assumptions and persistent errors. Preserve uncertainty and no-estimate counts. |
| Velocity and attitude | Keep optical rates separate from position differences and reported velocity. Identify exactly which body axes, course and climb are measured. Withhold unsupported quantities. |
| Timing | Compare spatial explanations before reporting a clock sign. Include uninformative intervals and shifts beyond the search limit. |
| Association | Measure how long since the last unique association and whether the two votes relied entirely on retained links. Include interrupted tracks. |
| Transport and visibility | Separate packet time, required future imagery and decision time. Preserve missing and delayed endpoints. Treat repeated weather renderings and appearance variants as correlated. |

## Evidence boundaries

1. **Existing image development.** Use unchanged recording identifiers and packet times. Check the original decision before adding diagnostics. Report paired opportunities, valid estimates, unsupported first alerts and unknown correspondence. Later successful matches cannot rescue the first alert.
2. **Analytical confirmation.** Use fresh station and measurement seeds only after recording the exact policy, event generator, measurement code, reference scorer, denominators and failure criteria. Include the seed allocation and all nuisance groups in the frozen plan. Run each declared arm on paired observations, preserving failures in the denominator. New draws on a shared circuit still share flight geometry.
3. **Unseen dynamics.** Reserve at least one trajectory family or motion distribution outside the repeated synthetic circuits. Evaluate acceleration and changing viewing geometry independently of visibility. A complete optical track is an assumption in analytical measurements.
4. **Field validation.** Requires synchronized local camera and decoded feed recordings, a surveyed or independently calibrated camera pose, a height datum check and reference correspondence independent of the compared report. Synthetic outcomes cannot establish these facts.

Archive the configurations, full denominators, direction-dependent sensitivity, initial and steady errors, timing of decisions and matched controls. Counts on overlapping windows and repeated measurements should never be presented as independent flights. Any change informed by prospective results requires a fresh confirmation set.

## Second motion family under preparation

`airwatch.analytic_pass.Pass` evaluates a path relative to the optical center without calling the airport flight simulator. At time zero, the defined horizontal speed, bearing, course and height are exact. In a fixed basis pointing forward and right at zero, acceleration has a constant longitudinal component and a sinusoidal lateral component. Vertical acceleration is constant. The closed-form position, velocity and acceleration are computed at the requested times, including distinct report and exposure times. Course does not establish body yaw, pitch or bank.

The path's clearance test lower-bounds **horizontal distance to the camera and height above the eye**, without examining any sensor samples. It makes no claim about obstacles, terrain or visibility. Hand-constructed fixtures check derivatives, signs and clearance over the valid interval from −17 to +10 seconds. No random validation draws were needed to implement these checks. The eventual sampling protocol must specify prior distributions, exclusions, a bounded redraw procedure and the number of geometric redraws reported.

## Measurement design before sampling

The generator in `airwatch.pass_measurements` has separate inputs for drawing geometry and sensor innovations. Only hand-built fixtures were used to check these calculations. No prospective data has been generated as part of these checks.

| Stratification at zero | Ranges |
|---|---|
| Ground distance | 900–1,400 m, 1,800–2,700 m, 3,200–5,200 m |
| Course aspect, zero approaching the eye | 0–35°, 60–120°, 145–180° |
| Horizontal speed | 26–43 m/s, 60–82 m/s |

Within a stratum use uniform draws, either side of the line of sight with equal probability and uniform compass bearing. Height at zero is 80–480 m above the eye. The initial climb rate ranges from −4 to +4 m/s. Longitudinal and vertical acceleration range between ±0.45 and ±0.12 m/s², respectively. Lateral acceleration has amplitude 1–4 m/s² with period 16–32 seconds and uniform phase. Before any measurements, reject a path with a clearance bound under 300 m horizontally or 30 m vertically at any time on the interval. Retain each rejection count. Terminate with a recorded failure if all 128 draws fail. These draws are a controlled test of geometry. They do not estimate actual KDAB traffic frequencies.

Simulate 80 prior and 45 subsequent reports with intervals near 200 ms and select the following nominal 30 Hz camera exposure. A station shares fixed underlying standard-normal draws across all of its measurement variants. Every correlation below refers to 200 ms and scales with the actual interval. Start both correlated processes at stationary variance. The independent camera input contains direction only. No weather name is assigned to an assumed angular error.

| Profile | Position σ / correlation | Optical σ / correlation | Alignment σ | Sampling jitter σ |
|---|---|---|---|---|
| Nominal | 3 m / 0.9 | 0.02° / 0 | 0.015° | 0 |
| Larger | 6 m / 0.9 | 0.02° / 0 | 0.015° | 0 |
| Quick | 3 m / 0.4 | 0.02° / 0 | 0.015° | 0 |
| Slow | 6 m / 0.975 | 0.02° / 0 | 0.015° | 0 |
| Optics | 3 m / 0.9 | 0.06° / 0 | 0.015° | 0 |
| Persistent optics | 3 m / 0.9 | 0.06° / 0.95 | 0.015° | 0 |
| Jitter | 3 m / 0.9 | 0.02° / 0 | 0.015° | 40 ms |
| Combined | 6 m / 0.975 | 0.06° / 0.95 | 0.03° | 40 ms |

Position standard deviations apply to each ENU coordinate and angular standard deviations to both tangent axes. Clip jitter at ±120 ms. When a report has both a fixed delay and sampling jitter, evaluate its position once at the jointly shifted time. A camera calibration error stays fixed for the station. Scoring must retain both apparent disagreements in the absence of any spatial intervention and undetected shifts, including when matched baseline errors already triggered an indication.

## Counting independent opportunities

For binary endpoints, `airwatch.station_precision.binary` takes one paired row per station in a **single** condition and intervention. Treat an unavailable estimate as a failure for an unconditional measurement success endpoint. Publish the number of unavailable estimates separately. Never pool profiles, interventions, repeated video frames or fitted windows as additional independent stations. Coupled arms always use the same station. Keep the circuit and independent path families separate.

Report the candidate and reference totals, paired gains and losses, and the change in success proportion. The weights are each stratum's share of the allocated stations. The descriptive standard error uses the sum over strata of sample variance times stratum count, divided after taking the square root by the total number of stations. Compute it directly on within-station differences for paired comparisons. A stratum with only one station makes that standard error unavailable.

Under independent draws conditional on the design, a conservative pointwise Hoeffding interval extends by the outcome width times √(log(2/α)/(2n)) on each side. Width is one for a binary proportion and two for a paired difference. Intersect with the possible outcome range. When an arm sees zero occurrences of an outcome in n trials, the separate one-sided upper bound on that unseen outcome is 1 − α^(1/n). The product of independent nonoccurrence probabilities is at most the nth power of their arithmetic mean. This allows unequal probabilities across predetermined stations. At α = 0.05, zero events over 320 independent draws still permits a mean probability around 0.93%. No such interpretation applies to 320 overlapping windows from one recording.

These intervals quantify sampling variability under the generator only. They are pointwise and give no simultaneous guarantee over a sweep. A family of primary comparisons needs a predeclared multiplicity rule. No interval here bounds simulator bias or field error.

## Candidate interventions for the analytical position test

The detector sees only measurement timestamps, independent optical bearings and relative reported positions. A single paired block changes the reported position while preserving the prior trajectory, noise, observation sequence and clock. A second block uses exactly the same draws with 200 ms of additional report sampling delay from the intervention onward. Both contain their own zero-spatial-change control.

* At 5, 10, 15, 25, 50 and 100 m test instantaneous lateral displacement, true vertical, fixed east, fixed north, fixed horizontal at 45° to the initial azimuth, and fixed horizontal along that azimuth.
* Include a 150 m change along the evolving three-dimensional ray. It has zero true transverse component. Keep it distinct from a fixed horizontal shift along the initial azimuth, which can be visible.
* Test a simultaneous 20 m fixed sideways and 15 m vertical change, plus lateral drifts of 1 and 2 m/s. The drifts have only nine seconds of observation after onset. Do not generalize them to the longer [drift replay](DRIFT.md).

This gives 41 arms per block. A block shares one sign with its timing counterpart. Retain the sign in the reference and balance it by design. These are candidate measurements until the protocol, analysis and seeds are frozen.

## First indications and fixed estimates

The paired analytical scorer in `airwatch.pass_assessment` uses the first active exposure after onset. It records any activity over the entire 16 s lead-in and rejects an attribution to the injected change if the corresponding zero-spatial-change arm was active before or after onset. This includes the timing-only control when both arms have a sampling delay. The denominator retains every station.

If a supporting change fit is available at that first response, take its two-component optical change as the immediate estimate. Otherwise take the trailing level estimate. This rule assumes the discrepancy began from a baseline of zero. Compare the chosen vector with the instantaneous projected spatial intervention at that packet. Record both the unmodified level error and the rolling-target error alongside it. Preserve the original rolling sign separately for comparison with earlier studies.

A correct direction requires at least 0.1 m of transverse signal and a positive dot product. A prompt accurate response additionally requires vector error at most 5 m and availability by two seconds. This is a stricter endpoint than a direction alone. It measures the transverse component, even for changes originally specified in geographic coordinates. Measure the signed vertical error of a **report jump** separately. The jump estimate cannot establish an optical altitude. Withhold step-accuracy scores for the ramps.

For a later estimate, select the first report at least 2.2 s after the initial indication whether or not the alert remains active. For an unselected accuracy check use the first report at or after five seconds on **every** station, even if no alert occurred. Both use the rolling mean and the contemporaneous projected target. Latencies in this study refer to the next 30 Hz exposure, excluding processing and transport.

Unit tests exercised hand-defined inputs, plus a separate code check over 40 earlier development stations with no reserved draws.

## Fixed analysis plan for the first paired station study

This plan fixes the allocation and endpoints before selection of the candidate on development data. A separate code and protocol freeze is required before sampling.

| Family | Geometry | Allocated stations |
|---|---|---:|
| Circuit | Five original trajectories × eight phases × eight new stations | 320 |
| Maneuver | Three ground distances × three course aspects × two speeds × twenty paths | 360 |

Alternate displacement sign by replicate, starting positive. For precision calculations, stratify by the geometry cell and assigned sign. Each station supplies the same measurement innovations to both methods, all eight profiles and both delay settings. With 41 cases per setting, two methods give 892,160 comparisons from 680 stations. New circuit timings share their five underlying trajectories. The maneuver family tests a different path model. Interpret the families separately.

The reference is Peak. Use four primary endpoints for each family, all without added clock delay.

1. Fraction of stations with a correctly directed 25 m lateral discrepancy measured within 5 m by 2 s under nominal noise.
2. The same fraction under slow 6 m noise.
3. Fraction with any active indication in the nine-second zero-shift period under slow 6 m noise.
4. The same false-response fraction under the combined persistent optical, report and timing stress.

For each endpoint, estimate both proportions and the candidate-minus-Peak difference. For the 24 intervals total across both families use α = 0.05/24. This is a Bonferroni allocation independent of correlation between endpoints. Endpoint-only unseen-outcome bounds are supplementary. Higher is better for the first two endpoints and lower for the final two. Report an unresolved comparison when the adjusted difference interval includes zero. The simulation makes no operational reliability claim.

The main table keeps raw indications, direction, promptness, displacement accuracy, fixed-time errors and matched follow-ups for every arm. For the prompt accuracy outcome assign exactly one category to every non-control station, in this order.

1. Already contaminated by an early indication or its corresponding control.
2. No post-change indication.
3. Insufficient transverse signal or incorrect first direction.
4. Correct direction after two seconds.
5. Timely direction but error above 5 m.
6. Timely, correctly directed and accurate within 5 m.

Subgroups by initial slant range, aspect and horizontal speed are descriptive. They cover selected nominal and combined cases without added delay. A stratum with no sampled members contributes no row. Radial and zero-shift controls have no direction success outcome. Count all their raw indications including those already active on entry.

## Freeze and verification procedure

The selector writes `docs/PASS_878.json` exactly once. Its entry point constructs the schedule and fingerprints the implementation and input circuits without sampling stations. Record the chosen candidate and its development rationale first. Commit the plan before invoking the campaign. The campaign compares the plan with the committed file and reconstructs its fingerprints before it can access a reserved station. A changed fingerprint, invalid geometry or incomplete receipt stops the study. Keep the failed case in the record. Never replace it with a more favorable seed.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m airwatch.pass_campaign "$r/Pass878" --until $until
python -m airwatch.pass_report "$r/Pass878" --publish "$r/Pass878Tables"
python -m airwatch.check_pass
```

The last command audits the published summary using the Python standard library. It checks the frozen protocol identifier, file hashes, paired count identities, coverage denominators, station roster, mutually exclusive failure counts, subgroup reconciliation and adjusted primary intervals. The original local receipts are required to recompute the optical measurements. All elapsed times are measured on the exposure clock. The two estimates of signed error along the camera axes are fixed-time values. The signed altitude jump column compares the fitted report change with the injected geographic vertical component at onset. Other error quantiles use absolute values or vector norms.

These commands describe the procedure only. The source and archive tests used hand-built fixtures and development inputs. Tests that fill a table using repeated copies of a fixture validate accounting and do not provide evidence of performance.

## Companion full-circuit controls

Exposure879 will use the same selection and separate fresh measurement draws on the five existing analytical circuits. Keep eight steady sensor profiles. Also use nominal, slow and combined noise in three additional modes each. They introduce a 200 ms delay in the second half of every minute, a one-second loss of the camera bearing at the end of every 20 seconds, or both. A missing bearing resets the estimator. Reacquisition of the correct track is assumed. There is no deliberate position displacement in any of these controls.

Each setting covers 20 draws per aircraft and 74,400 seconds of simulation (20.67 hours). The innovations are paired across methods and settings for each aircraft and repeat. Report the number of circuits with any indication and the longest uninterrupted run of active reports. Normalize episode starts and ten-second clusters by elapsed hours including outages. The fraction of active packets uses eligible measurements as its denominator. Five warm-up reports per continuous interval are ineligible. With one second of losses every twenty seconds this leaves 90% of the scheduled packets eligible. Check these counts independently in every circuit. Inspect both absolute time and count measures because an increase in alert duration can merge episodes.

These are separate descriptive diagnostics from the short-station endpoints. Repeated circuits are not independent flight geometries. The tests used separate development fixtures, with no new confirmation seeds drawn. Prepare the companion plan from the committed station protocol and commit that second plan before either trial starts.

```powershell
python -m airwatch.exposure_campaign --folder "$r/Exposure879" --until $until
python -m airwatch.exposure_report "$r/Exposure879" --publish "$r/Exposure879Tables"
python -m airwatch.check_exposure
```

## Candidate selection on development controls

Use the four rules requiring both optical level and jump support for their change branch. Screen each candidate using the worst setting, including timed and high-persistence cases. The research limits are 0.5 false episode starts per elapsed hour, 0.1% of measured control packets active and 5% raw responses on the purely radial 150 m shift. Use the complete Joint875 and Joint876 tables. These limits are design goals for method selection. They are not an aviation safety standard.

Among candidates meeting all three limits, maximize the sum of paired signed responses by two seconds over the 16 settings for lateral 25 m, vertical 15 m and oblique 25 m. Break ties using the number of attached optical change estimates within 5 m of their onset targets, then by the fixed order Joint5, Joint4, Joint soft, Joint3. If all fail, compare each candidate's largest ratio to its limit and use the smallest such ratio before the same tie rules. In this case explicitly report the failed development screen even if a later comparison is favorable.

The ranking uses development measurements only. The grouped scores are for selection, with repeated stations contributing across settings. Do not interpret them as independent observations. The selection procedure was set after pilot work and before the full sensitivity outcomes were available. Run `python -m airwatch.pass_selection` to audit it.

## Decision recorded before confirmation

The verified [Joint875 controls and Joint876 sensitivity](JOINT_CHANGE.md) select **Joint5** against Peak. Joint5 was the sole candidate within all three development limits. Its worst setting produced 0.339 false episodes/hour, 0.00834% active control samples and one raw response out of 320 purely radial shifts. Its pooled prompt selection score was 6,196 and the secondary attached-accuracy score was 4,824. Each score combines repeated settings. Joint3, Joint4 and Joint soft produced worst episode rates of 0.581, 1.210 and 3.339 per hour, respectively. Their additional sensitivity in individual conditions does not overturn the selection rule.

The principal development tradeoff is the loss of 28 net signed responses for a matched 25 m lateral shift and a gain of 79 for the same shift under slow 6 m errors. At small shifts and under rapid 6 m errors, Joint5 misses many changes. The confirmation asks if better early quantification and fewer noise responses survive new draws.

A favorable primary endpoint requires its adjusted paired interval to exclude zero in the intended direction. A significant reversal counts against the candidate. A mixed or unresolved set cannot support a blanket superiority claim. Report each family and endpoint, even if one looks unfavorable. In addition to the adjusted comparisons, flag any condition with more than 5% raw radial responses, more than 0.5 false episode starts per elapsed hour, or over 0.1% active eligible control packets as outside the corresponding engineering goal. Keep every failed condition in the tables. These limits describe the research comparison only.

Both plans must be committed before sampling. The station protocol binds the two development archive manifests and the text of this plan. Hash tracked text with LF endings on all checkouts and preserve binary bytes. No reserved geometry or innovation was sampled during selection.
