# Replay a timestamped 1 Hz target

This local diagnostic processes one aircraft and one calibrated optical stream in arrival order. It requires a timestamp attached to the actual position sample. Receiver capture, snapshot creation and network delivery are different events. If that extra measurement is unavailable, use the [untimed experiment](UNTIMED.md). No network receiver, rooftop calibration or live timestamp is included here.

## Quick comparison

From a checkout with the Airwatch dependencies installed, run these examples. They use a straight synthetic pass with 20 Hz bearings. The position sample age increases from 0.2 to 1.0 seconds at the eighth report. A persistent displacement, if requested, starts one report later.

```powershell
python -m airwatch.tag_stream --demo 0
python -m airwatch.tag_stream --demo 55
python -m airwatch.tag_stream --demo -55
python -m airwatch.tag_stream_check
```

The default research rule uses the [adaptive allowance and common calibration](TAG_ADAPT.md). In this illustration the zero case stayed quiet. The first estimates for ±55 m were +56.63 and −50.94 m. The reports compared at 9.2 s became available for a decision at 9.64 s. The 15 and 25 m positive examples produced no estimate. These deterministic checks illustrate the interface and are separate from the held study.

## Input contract

```powershell
python -m airwatch.tag_stream --events events.jsonl --id DEMO --method adaptive --calibration common
```

Use one JSON event per line, sorted by nondecreasing `arrival_s`. A path of `-` reads standard input. Seconds share a clock origin. This is an offline, single-target interface. Static optical reference correction must be applied upstream. The examples below describe event fields.

* A `frame` event has `data.t` for exposure time, `data.epoch` for the optical tracking session and an `observations` list. Each entry carries a local `track`, `eye_enu` in KDAB tangent metres and a unit `ray_enu`. Empty frames matter. Track labels need only be consistent within the optical stream.
* A `report` has `data.id`, snapshot `t`, comparison epoch `position_t`, independent `position_sample_s`, integer `position_token`, longitude `lon`, latitude `lat`, ellipsoidal height `h` and `velocity_enu_mps`. The velocity vector is in the KDAB tangent frame. Assign a unique token per position and retain it on repeats. Supply explicit timing fields without `seen_pos`.
* A `tick` with just `arrival_s` and `kind` releases due comparisons. Deliver periodic ticks and a final tick after the last release is due. Output time is the processing event time. It cannot precede receipt.

The reader rejects missing timing fields and conflicting repeated tokens. It skips duplicate tokens in a six-second window. It projects the position using velocity times the signed interval from sample to comparison. An interval outside −0.75 to 2 seconds, missing velocity or invalid position prevents that fix from contributing. If provided, `velocity_t` must precede or coincide with the snapshot and lie within 0.5 s of the position sample.

## Output and checks

One JSON result per released comparison. An unavailable check returns `insufficient_evidence` with null distance. An eligible result below or equal to the 10 m reporting threshold in magnitude returns `unresolved`. A larger limit gives `ahead` or `behind`, a signed lower estimate and a separate signed point estimate. These are synthetic, empirically calibrated diagnostics. A discrepancy cannot establish its cause. Evidence can outlast a temporary displacement, as shown in the [clearance test](AID_CYCLE.md).

The stream retains at most twelve linked releases. Link changes and lost bearings reset the history. Sequential and archived results agreed across all 2,823 observations from 270 histories of held seed 847008. The adaptive rule had 839 eligible updates, 97 above threshold and a maximum numerical difference below 0.00001 m. Reproduce with `python -m airwatch.tag_stream_check --folder Results/Recognition/weather/Forward10/TagTransfer` after generating the [transfer panel](TAG_ADAPT.md).

A Windows CPU run replayed 27,040 local events across 80 short sequences in 2.03 seconds, representing 1,280 simulated seconds. For the 1,280 events releasing a report, median processing was 1.62 ms, p95 2.60 ms and p99 2.81 ms. Timing excludes model initialization, image rendering, classification, ray extraction, input generation and file I/O. The benchmark repeats four generated inputs and measures computation only.
