# Distinguishing a jump from a slow position error

## Development question

An error that persists for many reports can look like a displacement even when successive packets look smooth. At 200 ms separation, both a 3 m process with correlation 0.9 and a 6 m process with correlation 0.975 have an increment variance of 1.8 m² per axis. Their absolute errors differ by a factor of two. Calibrating from roughness alone can miss this distinction.

Joint875 repeats every [Persistent873](PERSISTENT_DIRECTION.md) control circuit including gaps. The comparison has two independent **criteria**, both using the same measurements. Their probabilities must not be multiplied. All arms use a linked optical track and 5 Hz reports. Changes reset on a missing packet, an optical gap, or an identity epoch change.

## Level and change

1. **Peak** retains the original two consecutive votes against a two-second optical mean and a ±250 ms common timing allowance.
2. **Floor** also requires both votes to exceed a second radius. This uses 4.75 times the standard deviation of the mean under a 6 m per-axis exponential covariance with correlation 0.975 at 200 ms. Independent optical and calibration terms remain unchanged. Compute both radii on the actual uneven timestamps. This stress assumption is a design choice. No calibrated confidence level follows from it.
3. **Change candidates** retain every Floor vote. They can also respond to a single nine-packet quadratic [step contrast](REPORT_STEPS.md) with six reports before and three after its proposed onset. No ground truth, adjacent peak search or known onset enters the fit. Project away up to ±250 ms of fitted motion. Divide the remaining report jump by its nominal standard deviation times the larger of fit scatter and Peak inflation. Separately require a large enough optical contrast and agreement within the larger of three nominal report standard deviations and 35% of the fitted full jump.
4. **Joint candidates** also retain Floor. For the change branch require two successive optical level votes as well as the jump. Each endpoint can use any qualifying fit from the last eight reports including the current one. Its measured transverse change must point in the same direction as the current optical mean, with cosine above 0.7. Retain the latest qualifying onset when several pass. A level alone cannot use an expired fit.

| Rule | Minimum guarded report score | Minimum optical change score | Additional two-vote requirement on change branch |
|---|---:|---:|---|
| Change5 | 5 | 4 | None |
| Change4 | 4 | 3 | None |
| Joint5 | 5 | 4 | Nominal ×4 |
| Joint4 | 4 | 3 | Nominal ×4 |
| Joint soft | 4 | 3 | Nominal ×2.5 |
| Joint3 | 3 | 3 | Peak ×4 |

The optical and report contrasts share the reported positions. A strong contrast is evidence about a discontinuity in the report history, not an independent 3D fix. A sustained bias present from acquisition, gradual drift or a gap at onset can remove that evidence. The level channel remains available. A purely radial change is an important negative control for transverse claims.

## Controls and reproducibility

Runs use the same 1,500 analytical circuits with 15 error conditions, 20 coupled seeds per aircraft and five trajectories. The batch implementation checks Peak episode counts, active samples, clusters and measured coverage against the previous receipts. Tests compare every decision with the packet observer across block boundaries, late changes, gaps and new epochs. A cluster begins when the preceding episode start was more than ten seconds earlier.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m unittest airwatch.test_joint_change airwatch.test_joint_controls
python -m airwatch.joint_controls "$r" "$r/Joint875" --until $until
python -m airwatch.joint_control_report "$r" "$r/Joint875" --publish "$r/Joint875Tables"
python -m airwatch.check_joint_controls
```

## Sensitivity and quantification protocol

Joint876 uses the same 5,120 analytical station and error combinations as [Sustained874](PERSISTENT_DIRECTION.md). A signed response always requires a quiet control, no early response, an observable rolling transverse target and a positive dot product with it. No later response repairs the first. Keep every original Peak time, direction check and follow-up estimate unchanged.

The initial indication and the measurement of the displacement are distinct. A step can trigger before a two-second mean has settled. At each first response with an eligible change fit, evaluate three estimates against the **first altered packet**.

* Compare the optical step estimate and the current two-second optical mean with the same injected two-component transverse target at onset. The two ratios within 5 m share the same denominator.
* Compare the three-component report jump with the full injected displacement. A simultaneous clock change is an uncorrected nuisance for this measurement. This is a report estimate conditional on a locally smooth path. It cannot establish the aircraft's position along the camera ray.
* Measure onset error relative to the first changed report. Include fits with an incorrect onset. Decision delay instead uses actual exposure time from intervention, including the two post-onset reports needed by an exactly aligned fit.

The attached estimate count is a subset of signed first responses. The raw count also includes unsupported directions and nonquiet controls. A Floor response may have no fitting change. Compare first and 2.2 s follow-up mean errors separately with their contemporaneous targets. Report absent support as missing.

```powershell
python -m unittest airwatch.test_joint_sensitivity
python -m airwatch.joint_sensitivity "$r" "$r/Joint876" --until $until
python -m airwatch.joint_sensitivity_report "$r" "$r/Joint876" --publish "$r/Joint876Tables"
python -m airwatch.check_joint_sensitivity
```

## Streaming the decisions

```powershell
python -m airwatch.change_stream --events "$r/AxisExample852/events.jsonl" --id S04 --hold-ms 250
```

This is a local [arrival-event consumer](DELIVERY.md). Omit `--events` to read standard input. Use a calibrated optical stream and decoded 5 Hz reports. Each released frame carries the receiver decision time. An exposure timestamp, a fitted jump onset and a decision timestamp serve different purposes.

* `peak` contains the mean signed report-minus-camera discrepancy, timing envelope, support interval and original two-vote decision. `slow_radius_m` is the larger absolute error allowance. `active` and `started` compare the eight policies. A second episode can start if a change vote expires before the absolute level becomes strong enough.
* `changes` contains only the fits actually supporting the current votes, grouped by fitted onset. Read the named methods on each fit. The three-component estimate is a change in **reported** ENU position. The optical estimate is signed right and up in the local tangent plane. It measures the change across the ray. Neither estimate resolves absolute range.
* `since_unique_s` tracks the last uncontested in-gate observation on the link. `since_continuous_s` also requires uninterrupted measurement support. Null means no qualifying history. The mean and change counts identify how many contributors rely on a retained association.
* A new episode schedules one follow-up at the first packet at least 2.2 s later, even if the episode clears. `active_now` only describes that packet. Lost support, new camera epochs and end of input explicitly abandon outstanding measurements. Look for `followups` at report level and `unfinished` at frame level.

On the [illustrative S04 replay](EVIDENCE_PASS.md), the command released 474 exposures and 80 packets. All 71 available Peak intervals and their support agreed exactly with the combined stream. Five grouped follow-ups completed. The first change fit used six current matches and three historical associations. Its reported jump was approximately (0.00, 25.00, 10.00) m ENU and its optical jump was (25.46, 10.64) m right and up. The axes differ. This is one synthetic shift without added position noise. A three-run median of 171 ms per 16 seconds of precomputed events on the Windows CPU excludes rendering, recognition, parsing, output and transport delay.

## Replaying the streaming reporter on recorded synthetic imagery

Recorded877 uses the same 24 synthetic image sequences, twelve measurement draws per clip and four visibility profiles as [Anchor872](LINK_AGE.md). These are 1,152 paired blocks of 16 report conditions and eight policies, giving 147,456 comparisons. The studies share the same detections, optical tracks and simulated position errors. The visibility masks are applied to observations supplied to association. They do not rerender a physical occlusion or rerun the tracker.

The decision input ends at the first available exposure. Only the scorer receives the recording's reference labels or true onset. Require the exact original Peak first response, rolling error, age and attribution in every block. The bridge audit also covers all camera frames with visible observations of the same track back through the earliest contributing change sample, both rolling windows and the two last match anchors. An unknown or incorrect bridge excludes that first indication. A quiet paired baseline must have verified post-onset support. Keep unpaired raw alerts, including timing and radial controls, in their own counts.

The attached fit counts describe signed first responses with an eligible jump. The step accuracy denominator excludes gradual drift. A mixed delay and northward offset is scored against the northward displacement, with the delay treated as a nuisance. For follow-up errors both the initial and later supporting observations must be verified, including intervening visible frames. Missing updates remain missing. The weather, aircraft and flight phase splits use only the original uninterrupted inputs.

```powershell
python -m unittest airwatch.test_change_stream airwatch.test_change_recorded
python -m airwatch.change_recorded_campaign "$r" "$r/Recorded877" --until $until
python -m airwatch.change_recorded_report "$r" "$r/Recorded877" --publish "$r/Recorded877Tables"
python -m airwatch.check_change_recorded
```

## Joint875 full-circuit results

All 12,000 comparisons passed the receipt and pairing checks. The dominant development failure was Long6, with slowly varying 6 m errors. **Peak produced 2,586 false episodes and Joint5 produced one** on the same 100 circuits. Active samples fell from 35,537 to two among 371,500 eligible observations. Floor alone also had one episode. Its conservative radius accounts for the suppression in this condition. The separate question is how much sensitivity the jump evidence restores.

| Control | Peak | Floor | Change5 | Change4 | Joint5 | Joint4 | Joint soft | Joint3 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Matched | 2 | 0 | 0 | 4 | 0 | 0 | 0 | 0 |
| Long3 | 41 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Long6 | 2,586 | 1 | 1 | 7 | 1 | 1 | 1 | 12 |
| Quick6 | 0 | 0 | 5 | 270 | 0 | 0 | 5 | 0 |
| Timed quick6 | 0 | 0 | 17 | 296 | 0 | 0 | 5 | 0 |
| Switching noise | 7 | 0 | 27 | 151 | 7 | 25 | 69 | 1 |
| Combined | 5 | 0 | 12 | 62 | 6 | 14 | 33 | 0 |

Each row covers 20.67 hours of synthetic exposure. The values are episode counts. Requiring additional level evidence reduced the 17 isolated Change5 responses under Timed quick6 to zero for Joint5. In the switching condition Joint5 retained seven episodes, each on a different circuit, and increased active samples from Peak's 20 to 31. The six combined episodes under Joint5 exceeded Peak's five. The worst Joint5 rate was 0.339 starts per simulated hour. These development runs reuse trajectories and noise draws. They do not establish false-alarm rates from real camera observations.

[Comparison by condition](metrics/joint_875/summary.csv) · [Per-circuit results](metrics/joint_875/circuits.csv) · [Checksums](metrics/joint_875/manifest.json)

## Joint876 sensitivity and first estimates

The 2,211,840 development comparisons reuse 320 analytical stations. The table shows 25 m lateral steps with no added delay. Denominators include all 320 stations for each policy, including those with prior indications or nonquiet control streams. Onset errors and the within-5 m counts use only the indicated attached fits. The optical and rolling measurements are compared with the same injected transverse step at onset.

| Profile | Peak signed | Floor signed | Joint5 signed | Joint5 attached | Median optical / rolling error (m) | Within 5 m, optical / rolling |
|---|---:|---:|---:|---:|---:|---:|
| Matched | 286 | 45 | 258 | 258 | 2.16 / 9.56 | 249 / 40 |
| Long6 | 174 | 102 | 253 | 252 | 2.13 / 10.32 | 243 / 23 |
| Larger noise | 204 | 117 | 216 | 199 | 3.76 / 10.60 | 140 / 8 |
| Short memory | 7 | 0 | 81 | 81 | 5.69 / 9.15 | 35 / 4 |
| Quick6 | 0 | 0 | 22 | 22 | 12.36 / 9.47 | 0 / 1 |

Joint5 improved the estimate at the first response in 246 of 258 matched attached cases. Its median response delay was 1.27 s. It lost 29 signed responses and gained one compared with Peak under matched noise. Under Long6 it gained 105 and lost 26. Peak had 196 quiet Long6 controls and Joint5 had 320, so the difference includes how often the monitoring rule had already responded to noise.

Matched 10 m and 15 m lateral shifts produced only 13 and 139 Joint5 signed responses, respectively. For matched 50, 100 and 150 m lateral shifts, all 320 stations in each group responded with the correct direction and the attached fits identified the first altered packet in all three groups. At 150 m the median optical change error was 2.39 m compared with 106.79 m for the immediate rolling estimate. These results assume an abrupt step and a continuous optical association. Quick6 illustrates the cost of rapid position errors. None of its 22 attached optical estimates at 25 m was within 5 m.

[Timing, sensitivity and estimate errors](metrics/joint_876/summary.csv) · [Checksums](metrics/joint_876/manifest.json) · [Selection rule](INTEGRITY_VALIDATION.md)

## Recorded877 · synthetic camera results

The [full table](metrics/recorded_877/summary.csv) reconciled 147,456 comparisons, including the original Peak results for the same optical histories and noise draws. Each row below has 288 opportunities, from 24 synthetic clips at 720p with 12 report draws. There are no new rendered flights. Delay is measured on the exposure clock without delivery buffering. A signed change needs a quiet usable paired control and verified attribution from the relevant optical history. A signed response means the correct half-plane. The estimate can still be inaccurate.

| Injected change | Peak signed | Joint5 signed | Joint5 by 2 s | Attached jump | Jump within 5 m | Rolling estimate within 5 m |
|---|---:|---:|---:|---:|---:|---:|
| Lateral 10 m | 90 | 9 | 9 | 9 | 9 | 7 |
| Lateral 25 m | 287 | 206 | 186 | 186 | 183 | 0 |
| Lateral 100 m | 276 | 276 | 206 | 179 | 176 | 0 |
| Vertical 10 m | 170 | 41 | 41 | 41 | 40 | 35 |
| North 25 m with 200 ms lag | 275 | 191 | 189 | 189 | 184 | 7 |
| Lateral growth 2 m/s | 196 | 0 | 0 | — | — | — |

The last two columns compare optical estimates against the first altered packet on the same attached fits. Vertical here describes the injected change. The scoring target remains its projection onto the optical plane. Under the mixed change, only 18 of 189 full ENU report jumps were within 5 m of the geographic translation. Their median error was 9.12 m. The optical contrast reached 2.32 m median transverse error. Timing and position remain confounded in the full report change.

For 25 m lateral steps, the median matched jump error was 1.99 m versus 10.48 m for the current rolling mean. All 186 attached fits correctly located the first altered report. Among 175 verified follow-ups 2.2 s after first response, 146 rolling estimates were within 5 m versus three at that first response. Those follow-ups have a different denominator. The Joint5 response counts were 29/48 for Heavy, 91/120 for ReserveLight and 86/120 for ReserveSquall. The Heavy group contains only the two Diamond models and the other groups include more aircraft. Weather alone cannot explain the difference.

**The main loss was interruption at the change.** Masking 0.4 s of camera observations around onset reduced Joint5 from 206 to 50 signed responses at 25 m and eliminated every attached fit. Peak retained 282. With no prior association or a two-second interruption, neither rule produced a verified response at 25 m. At 100 m Joint5 gave 12 raw indications in each of those latter conditions, all with unknown attribution. The intact camera trials had zero Joint5 indications on the unchanged, 200 ms delayed and 150 m purely radial controls. These are short clips, so they cannot replace the full-circuit false-response study.

The sharp-change rule misses gradual errors and can lose its comparison across a visual interruption. Preserve the [drift measurements](DRIFT.md) separately. A future gap-aware test must retain or verify the same optical association, expose the missing interval explicitly and evaluate false responses with gaps in unchanged data.
