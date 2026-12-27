# When report age changes separately from position

[Follow-up comparing three ways to handle a missing timestamp](CLOCK_GAPS.md)

A three-second gap in the second clock changed the result substantially. In the broadside test with a half-second age change three seconds before displacement, early correction recovered 173 of 360 signed shifts with complete timing. With the gap, it recovered only 25. False responses rose from 1 to 9 on the same 180 controls. The gap was imposed in simulation. No service delay distribution was inferred from footage.

[All 144 aggregate rows](metrics/pulse/clock_offsets.csv) · [Replay](../airwatch/clock_offsets.py) · [Prior correction rules](CLOCK_PRECHECK.md) · [Offline clock audit](WITNESS_AUDIT.md)

## Comparison

Run seeds 7518000–7518179 with the [controlled trajectory](GEOMETRY_CONTROL.md) at 60 m/s, 1,800 m reference slant range and 10% or 100% transverse motion. Use the API-only timing change at 1 Hz. The declared timing, noisy camera rays, report losses and delivered frames are paired across methods. The independent timestamp follows the state with 100 ms Gaussian noise. This is a hypothetical measurement.

Compare no extra position age and a 0.5 s increase starting three seconds before, at, or three seconds after the onset of a ±30 m displacement. Apply the same timing to an unshifted control. In the gap condition, remove only the independent timestamp from source pulses in the interval from one second before the age step up to, but excluding, two seconds after. Center that interval on displacement onset for the no-age case. Keep the other stamps identical. No onset or gap labels enter the decision.

Late correction adjusts a first candidate using the median change in age. Raw correction moves each position along its reported velocity by the measured age before checking camera agreement. Median correction smooths that age over up to three valid samples within three seconds. Both early rules pass through a position unchanged if its timestamp is missing.

## Broadside results

Each cell gives **false controls / forward successes / backward successes**, each out of 180. A success requires a verified link, correct sign, absolute estimate over 15 m, no premature response and a silent matched control. A miss or abstention stays in the denominator. These are paired synthetic histories, not independent aircraft encounters.

| Extra age onset relative to shift | Witness | Late | Raw | Median |
|---|---|---:|---:|---:|
| None | Complete | 0 / 120 / 110 | 1 / 86 / 85 | 0 / 103 / 99 |
| −3 s | Complete | 2 / 9 / 6 | 1 / 87 / 86 | 1 / 75 / 54 |
| Same time | Complete | 6 / 0 / 138 | 1 / 87 / 86 | 2 / 81 / 78 |
| +3 s | Complete | 1 / 58 / 54 | 1 / 87 / 86 | 4 / 78 / 66 |
| None | Gap | 0 / 64 / 51 | 0 / 101 / 93 | 0 / 112 / 102 |
| −3 s | Gap | 0 / 5 / 4 | 9 / 9 / 16 | 13 / 16 / 21 |
| Same time | Gap | 3 / 0 / 44 | 16 / 86 / 28 | 20 / 89 / 39 |
| +3 s | Gap | 2 / 54 / 50 | 17 / 42 / 38 | 15 / 50 / 45 |

**A quiet control count can hide missing evidence.** For simultaneous changes with a gap, late correction yielded three false controls, but 69 controls had no candidate and another 60 had too few stamps. Raw correction recovered 28 backward shifts, only one within 5 m. Under complete timing it recovered 86 backward shifts, 44 within 5 m. At 10% transverse motion the corresponding counts with a gap were 36 and one.

There is no universally best placement of the timing check. Without additional age, skipping some noisy corrections even helped. A first response triggered by the earlier age change can consume the only decision before the displacement arrives. This experiment does not establish that a gap is detectable in advance or that a delayed decision would solve it. Keep the timing evidence separate from the alarm and measure coverage, error and delay together.

## Reproduction

```powershell
$until = [DateTimeOffset]::UtcNow.AddMinutes(45).ToString('o')
python -B -m airwatch.clock_offsets Results/Recognition/weather/screen Results/offsets.csv --count 180 --until $until
python -B -m unittest airwatch.test_clock_offsets airwatch.test_clock_precheck
```

Use a fresh output file. Each CSV difference is relative to late correction in the same condition, with paired standard errors over 60 groups of three timing draws. For controls it measures false releases. For shifted arms it measures paired successes. See the original [clock study](CLOCK_WITNESS.md) for the difference between state time and a duplicated feed timestamp.
