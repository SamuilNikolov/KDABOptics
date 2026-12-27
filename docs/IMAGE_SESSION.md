# Check one camera track against a 1 Hz report stream

Start with the offline timing audit. It distinguishes an unavailable measurement time, a late image, a broken visual track and a disagreement between models. It uses local data only. The [virtual tower](TOWER.md) displays image-only type recognition separately. This audit does not consume its overlay, transmit messages or issue an operational alarm.

## Try three short replays

Run these from the [configured project root](SETUP.md). The examples use synthetic bearings and reports. They need NumPy and the checked-in model files. No Unreal or local training archives are needed for the demos.

```powershell
python -m airwatch.image_session --demo -70
python -m airwatch.image_session --demo 0
python -m airwatch.image_session --demo -70 --source receipt
```

| Scenario | Result | Interpretation |
|---|---|---|
| Crossing, report 70 m behind | `candidate_for_review` | The original direction rule estimates −70 m. All three stricter rules withhold an answer. |
| Same hidden delay, no shift | `no_agreement_over_10m` | No linked pair clears 10 m in both inputs with the same sign. |
| Same −70 m shift, receipt times only | `no_position_times` | The reader has no accepted time for the original position measurement. |

In the first example, all 11 reports have an accepted time. A latency change makes one measurement time move backward. At 6.6 s the candidate uses an exposure at 3.2 s, a 3.4 s difference despite a 0.6 s delivery delay after API publication. The report arrives at 1 Hz throughout. A negative discrepancy means the reported aircraft position is behind the camera-supported position along its motion.

## Read a local episode

```powershell
Get-Content -LiteralPath .\episode.jsonl | python -m airwatch.image_session
```

Use one fixed camera, one reported aircraft and one uninterrupted track episode of at most 20 seconds. Start a new episode after re-aiming. Use a common local time origin in seconds and preserve **delivery order**, with frames before reports on ties. The [input format](IMAGE_EPOCH.md) accepts up to 2,048 frames and three visual tracks per frame. The audit caps each episode at 128 reports. It expects measured bearings, not a raw video or a latitude/longitude file.

```json
{"arrival":1.04,"t":1.0,"objects":[[0,1,0,7]]}
{"release":1.6,"api":1.4,"sample":1.0,"point":[0,1000,0],"velocity":[40,0,0],"time_source":"position"}
```

- The frame gives receipt time, exposure time and a list of east, north, up unit bearings with local track numbers. Leave the list empty on a miss. Use a new number if a track breaks.
- The report gives local release time, API time, position measurement time, camera-relative east, north, up metres and velocity in m/s. API and release times must advance. Set `sample` to null when missing. Use `time_source` of `position` only for a documented measurement epoch. Other accepted sources are `pulse`, `api`, `receipt` and `unknown`. Omitted sources are unknown.
- The output contains aggregate timings and first candidates. It omits aircraft identifiers, original coordinates and track numbers. Keep original observations private.

## Find the limiting step

| Output | What to inspect |
|---|---|
| `missing`, `untrusted`, `future`, `accepted` | These mutually exclusive counts sum to reports. Future means later than local release. |
| `after_api`, `duplicate`, `retreat` | Diagnostics on accepted timestamps. They can overlap. Acceptance cannot establish clock accuracy. |
| `delivered_frame` | A delivered exposure was within 67 ms of a retained timestamp. A late frame cannot change an earlier decision. |
| `usable_link`, `linked_pair` | Bearing geometry and association checks passed on one observation or two retained reports with visual continuity. |
| `same_sign` | Both optical and motion differences exceed 10 m in the same direction. |
| `timing_s` | Median, p95 and extremes for delivery, API cadence, apparent sample age and image alignment. Null means unavailable. |
| `candidates` | First release, exposure and signed metres for each rule. Results at different releases refer to different measurements. |

The four outputs are correlated. `source` is the [original direction rule](IMAGE_JUMP.md). `recalibrated` uses the same network with a stricter cutoff. `direction` and `distance` use the [broader training conditions](IMAGE_BROAD.md). The status summarizes whether any rule returned a candidate. It is not a vote. These methods can miss real shifts or trigger on incorrect clocks. See the [calibration sensitivity check](IMAGE_STABILITY.md).

## First rooftop visit

If you have a second timestamp for the position, run the [optional provenance check](WITNESS_AUDIT.md) on the extended file. It preserves the original decisions and records missing, late and suspect times separately.

Use the [phone checklist](PHONE_PILOT.md) to verify real angular resolution, pose and exposure timing. Record unmodified video, a separate exposure log, clock reference checks at the beginning and end, and the documented source of each feed timestamp. Preserve repeated reports, dropped intervals and quiet windows. Compare actual exposure gaps and delivered-frame coverage before interpreting metre estimates. Reserve separate capture days for fitting and evaluation. A real-world detection rate is still unknown.

## Ordered replay verification

With the [extended study archives](IMAGE_BROAD.md) already available locally, run the following checks.

```powershell
$d = "Results/Recognition/weather/Forward10"
python -m airwatch.image_session --check "$d" --count 4
python -m airwatch.image_session --check "$d" --channel outside --count 2
python -m airwatch.image_session --check "$d" --channel return --count 2
python -m unittest airwatch.test_image_session
```

The three checks compared all four outputs with the batch calculations on 2,160 histories and 27,039 reports. Candidate decisions, release times and distances matched to 0.000001 m. The local p95 was 0.62–0.68 ms per report, excluding image processing, rendering and I/O. The runs lasted 08:25:46–08:26:14 UTC on 27 December 2026. Each synthetic history lasted up to 16 seconds.
