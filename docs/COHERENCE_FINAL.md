# Held-out 1 Hz timing results

**Extra camera evidence recovered 365 more signed shifts under shared delay and triggered on 73 more unshifted controls.** The effect varied with viewing angle and report age. These tests cannot establish whether an actual discrepancy was caused by spoofing, jamming or stale data.

[Study plan](COHERENCE.md) · [Exploratory results](COHERENCE_EXPLORE.md) · [All screens](metrics/pulse/coherence_confirm.csv) · [Camera comparisons](metrics/pulse/coherence_camera_confirm.csv) · [Real footage](REAL_PASSES.md)

## What was held out

The worker stopped at the 21:08:21 UTC deadline on 27 December 2026. It exited with 3,301 complete batches and no partial output. We used complete 18-batch blocks only. Batches 0–71 were for fitting, 72–179 for calibration, 180–1079 for exploration and 1080–3293 for confirmation. The last seven batches were excluded. No outcomes from confirmation were opened until the deadline.

The 123 confirmation blocks contain 2,214 fresh timing draws on ten reused synthetic DA62 and A320neo views. Each scenario has 22,140 controls and 22,140 shifts in each direction. These are repeated simulations on the same imagery. The [new cloud renderer](TOWER_SKIES.md) and real footage did not produce these camera tracks. Timing draws cannot substitute for independent flights.

## First decisions

Each screen starts with the same camera-supported candidate. The report screen uses timing and kinematic evidence after that point. Fusion adds optical features to the screen. A successful shift requires a correct sign after onset, a verified link and a silent paired control. The last two columns include all 44,280 shifted histories, even if no candidate appeared. The 5 m column counts successful shifts whose displacement estimate was also within 5 m.

| Condition | Screen | False controls | Forward | Backward | Within 5 m | Signed success |
|---|---|---:|---:|---:|---:|---:|
| Shared delay | Original | 5,095 | 3,243 | 6,138 | 2,721 | 21.19% |
| | Fixed 0.65 s | 823 | 2,580 | 6,784 | 2,223 | 21.15% |
| | Calibrated seconds | 71 | 2,054 | 5,547 | 1,881 | 17.17% |
| | Report | 159 | 2,435 | 5,264 | 2,018 | 17.39% |
| | Fusion | 232 | 2,524 | 5,540 | 2,164 | 18.21% |
| API delay change | Report | 3 | 4,738 | 3,266 | 5,953 | 18.08% |
| | Fusion | 4 | 4,980 | 3,521 | 6,369 | 19.20% |
| Hidden position age | Report | 214 | 2,856 | 4,226 | 2,711 | 15.99% |
| | Fusion | 330 | 2,924 | 4,505 | 2,891 | 16.78% |
| Age clears | Report | 709 | 5,513 | 2,214 | 2,626 | 17.45% |
| | Fusion | 657 | 5,519 | 2,406 | 2,787 | 17.90% |
| Severe age | Report | 11,065 | 271 | 1,805 | 289 | 4.69% |
| | Fusion | 11,700 | 243 | 1,622 | 264 | 4.21% |
| Age clears with velocity error | Report | 653 | 5,082 | 2,118 | 2,326 | 16.26% |
| | Fusion | 569 | 5,027 | 2,280 | 2,409 | 16.50% |

Under shared delay, fusion reduced the original false response rate from 23.01% to 1.05%. Report scoring reached 0.72%. Fusion improved signed success relative to report scoring by 0.402 percentage points forward and 1.247 backward, with paired standard errors of 0.064 and 0.106 points. The false response increase was 0.330 points with standard error 0.054. These errors describe timing variability on fixed views.

Fusion had no forward candidate in 17,376 histories and withheld 2,195 more. Backward counts were 12,789 absent and 3,676 withheld. A missing response cannot establish that a report was accurate. At the last accepted revision up to 3.5 s later, fusion gave 195 false responses, 7,822 paired successes and 1,897 successes within 5 m. The revision reduced false responses but also lost 242 paired successes.

## Where the comparison breaks down

* With under 10% of velocity transverse to the camera, fusion lost 24 forward and 35 backward successes relative to report scoring, out of 4,428 per direction. At 15% or more it gained 133 forward and 308 backward, out of 13,284 each. Different views also have different speeds and aircraft.
* Under shared delay, neither score recovered any of 3,690 forward 10 m shifts. Fusion recovered 173 backward. At 60 m, fusion recovered 1,470 forward and 1,967 backward out of 3,690 each. There is no single reliable detection distance.
* A 0.75–1.30 s hidden age increase overwhelmed the screens. Fusion flagged 11,700/22,140 unshifted controls. Real position timestamps with independently characterized uncertainty and calibrated rooftop measurements are prerequisites for a field claim. No default threshold changed.

## Verification

Follow the [study commands](COHERENCE.md) with `--blind --end 3294` on the retained local cache. The two aggregate files have 1,120 and 4,800 rows. The following verification needs no private data.

```powershell
$d = 'docs/metrics/pulse'
python -B -m airwatch.coherence_check "$d/coherence_confirm.csv" "$d/coherence_camera_confirm.csv"
```

The consistency audit passed on 123 paired blocks. The final Python suite passed 2,080 tests. The [ticket board](TICKETS.md) lists pending synchronized field work and weather validation.
