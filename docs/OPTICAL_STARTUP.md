# Optical comparisons during calibration

The [transverse interval study](TRANSVERSE_UNCERTAINTY.md) found that learning the noise level reduced false responses on noisy continuous tracks. On short synthetic camera passes the same rule could spend most of the pass calibrating. This experiment varies the threshold from the first eligible measurement to the end of calibration. It scores lost measurements alongside false responses and detection delay.

## Initialization choices

Each method receives the same rolling camera and report history. All comparisons use a ±250 ms timing allowance, the same two-second averaging scheme and the same nominal radius of four modeled standard deviations. Inflation scales the radius. A response requires two consecutive eligible measurements with the origin outside the region. A break in optical support clears the votes and calibration. Switching scales alone preserves a run if each individual comparison passes its own threshold.

The packet roughness factor R uses earlier report deviations from local constant motion. The residual factor A uses differences between adjacent earlier means of the discrepancy across the sightline. Both factors lie between one and four. The three stages below refer to the data that have arrived so far. A missing output is an abstention.

| Policy | Neither factor ready | R ready | Both ready |
|---|---:|---:|---:|
| Nominal | 1 | 1 | 1 |
| Roughness | Abstain | R | R |
| Minimum | Abstain | Abstain | min(R, A) |
| Immediate | 1 | 1 | min(R, A) |
| Staged | 1 | R | min(R, A) |
| Guarded | 1.5 | R | min(R, A) |
| Cautious | 2 | R | min(R, A) |

## Whole-circuit controls

Startup853 uses analytical camera bearings, an ideal fixed association and 5 Hz reports. The first 30 Hz exposure at or after each report supplies the camera bearing. Five simulated paths last 3,720 seconds in total. Twenty measurement draws give 20.67 hours per condition and policy. All policies and treatments reuse the same underlying path and paired noise draws. Do not add their durations together as independent flight time. There are no spatial interventions in this study.

The reference case has 3 m position noise per axis with correlation 0.9 over 200 ms, independent 0.02° bearing noise per axis and a shared 0.015° angular offset. The eight alternatives are as follows.

* Double position noise, shorten correlation to 0.4, or increase independent bearing noise to 0.06° in separate treatments.
* Switch the position scale between 3 and 6 m every 30 seconds, or switch the time error between zero and −200 ms on the same schedule.
* Suppress camera support during the final second of each 20-second interval with either 3 or 6 m position noise.
* Combine the scale switches, clock switches, interruptions, increased bearing noise and 40 ms timestamp jitter. Cap total timing error at ±250 ms.

Count each newly persistent response once per episode. Group consecutive episode starts separated by at most ten seconds into one cluster. Divide counts by elapsed circuit hours including gaps. The measured fraction uses all scheduled reports. Active fraction uses measurements that the method actually released. Stage counts classify episodes by the second vote. A threshold can split one long response into multiple short ones, so fewer active packets need not mean fewer episodes.

### False responses over long runs

The [circuit results](metrics/startup_853/summary.csv) and per-circuit receipts reconcile across all 6,300 runs with `python -m airwatch.check_startup`. Rates below count episodes per **elapsed simulated hour**, including periods when no comparison was available. Each cell covers 100 circuits. Simulated noise changes make a substantial difference.

| Condition | Nominal | Roughness | Minimum | Guarded |
| --- | ---: | ---: | ---: | ---: |
| Matched | 0.48 | 0.29 | 0.44 | 0.44 |
| 6 m report noise | 160.35 | 0.53 | 8.32 | 8.52 |
| Alternating 3 and 6 m noise | 76.02 | 12.87 | 21.53 | 21.53 |
| Alternating clock error | 0.58 | 0.44 | 0.53 | 0.53 |
| Noisier bearings | 1.40 | 1.16 | 1.16 | 1.16 |
| Interrupted with 6 m noise | 155.03 | 0.73 | 4.94 | 9.24 |
| Combined disturbances | 85.21 | 9.97 | 17.27 | 18.87 |

With 6 m position noise, roughness alone measured 99.35% of packets and produced 11 episodes, against 172 with minimum and 3,314 with nominal. Interrupted tracks cost more. Roughness measured 71.00%, minimum 42.51% and guarded 90.00% of packets. Under interrupted noisy conditions guarded produced 191 episodes. Of those, 77 started before the first noise estimate and 102 after both became available. Raising the initial factor to two removed those 77 early episodes.

**Changing noise remains the major failure.** With the alternating noise scale, 95 of 100 circuits had a roughness response. All 445 guarded episodes started after both factors became available. Raising the initial threshold cannot fix that pattern. The short unchanged camera clips with zero nominal alerts gave too little exposure to characterize this risk. These are analytical controls, without the visual tracking errors of a deployed camera.

## Short synthetic camera passes

RecordedStartup854 uses the 24 tracked synthetic image recordings, 12 paired report draws and ten position cases of RecordedRegion848. Position changes begin seven seconds into each 16-second clip. The trial verifies that nominal, roughness and minimum replay the earlier receipts exactly. The provisional methods must preserve the nominal camera support. An unsupported first response cannot be replaced by a later success.

A paired detection needs a verified first response and a usable unchanged control free of responses. The changes table reports gains and losses relative to nominal and minimum. Delay differences compare only trials with paired responses under both methods. These short clips and the analytical controls have different noise, visibility and association assumptions.

### Recorded synthetic results

[RecordedStartup854](metrics/recorded_startup_854/summary.csv) covers 20,160 case and policy evaluations. The [paired differences](metrics/recorded_startup_854/changes.csv) compare policies on exactly the same optical frames. Each column below has 288 opportunities. Delays apply only to successful paired 25 m responses.

| Policy | 25 m lateral | Median delay | 10 m lateral | 10 m vertical | 2 m/s drift |
| --- | ---: | ---: | ---: | ---: | ---: |
| Nominal | 288 | 1.27 s | 173 | 249 | 251 |
| Roughness | 266 | 1.44 s | 113 | 198 | 208 |
| Minimum | 146 | 4.65 s | 83 | 135 | 181 |
| Immediate | 288 | 1.27 s | 165 | 248 | 246 |
| Staged | 288 | 1.36 s | 157 | 240 | 245 |
| Guarded | 288 | 1.45 s | 120 | 205 | 220 |
| Cautious | 287 | 1.45 s | 120 | 203 | 213 |

Minimum had an eligible measurement in only 154 of the 288 lateral 25 m trials. Guarded retained all 288 paired responses and 209 arrived within two seconds. Roughness gave fewer false episodes in the long noisy controls but lost 22 of these larger changes. None of the seven policies triggered on the unchanged short noisy clips. This agreement hides the large differences on longer and nonstationary controls. Verify with `python -m airwatch.check_recorded_startup`.

## Reproduction

Use fresh folders or resume an identical campaign after it stops. Both studies are local development replays. They require the existing circuit inputs and, for the image study, the frozen optical and result receipts.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m airwatch.startup_campaign "$r/Startup853" --repeats 20 --until $until
python -m airwatch.startup_report "$r/Startup853" --publish "$r/Startup853Tables"
python -m airwatch.recorded_startup_campaign "$r/Cadence836" "$r/RecordedRegion848" "$r/RecordedStartup854" --until $until
python -m airwatch.recorded_startup_report "$r/Cadence836" "$r/RecordedRegion848" "$r/RecordedStartup854" --publish "$r/RecordedStartup854Tables"
```
