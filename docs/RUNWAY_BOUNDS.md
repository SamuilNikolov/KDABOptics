# How much does independent runway information narrow the depth interval?

A position shift straight along the sightline causes no angular change. A possible extra constraint is independent evidence that an aircraft is somewhere above one of the mapped runway strips. In the KDAB test scene the camera is about 283 m sideways from the 07L axis and 219 m from 07R. Looking nearly along a runway amplifies small pointing and lateral position errors. This comparison measures the resulting ambiguity in metres.

**Use only if that runway condition can be justified without the report.** There is no runway occupancy classifier here. A taxiway, an early turn, a visual detection on a different object, or a biased map can defeat the assumption. The aircraft need not be on the ground. No terrain elevation, wheel contact, model type or nominal aircraft height enters the calculation.

## Geometry

Let x be a fixed, calibrated optical center in the KDAB local ENU frame, u a measured unit bearing, and r the unknown slant distance. For angular error at most α, the true point is within distance r δ of x + r u, with δ = 2 sin(α/2). For runway origin o and either horizontal unit axis a use h = (x − o) · a and d = u · a. A permissible station or lateral coordinate in [A,B] requires

```
 r (d − δ) ≤ B − h
−r (d + δ) ≤ h − A
```

Intersect these inequalities with r ≥ 0. Use station [0,L] and lateral interval [−w,w]. Project the surviving ranges into local height using x_z + r (u_z ± δ), accounting for either sign. Use the smallest enclosing interval over every measured bearing and both 07L and 07R. A surviving unbounded candidate prevents a measurement. An empty set also yields no measurement. No report is used to choose a ray or a runway.

Subtract the optical interval from the reported distance or local up coordinate. Expand both ends by a report position allowance and the product of a speed limit with exposure lag plus the clock allowance. For range use 90 m/s and for vertical motion use 15 m/s. The signed targets are the difference of slant distances and the difference of local up coordinates at the effective report time, respectively. These two components are neither independent nor orthogonal.

## Development replay

Use the 24 Cadence836 camera histories, 12 report draws, and the six profiles of [Camera905](GATE_CAMERA.md). The flight generator follows each runway axis exactly throughout these measurement segments, which is very favorable. Report outcomes for half widths of 3, 10, 25 and 45 m to test sensitivity to that assumption. These settings represent possible location constraints, not charted widths. A separate analytical stress test will move the actual aircraft off the centerline. Repeated histories are not new flights.

Use the first exposure at or after each of the last 45 packet stamps (at most 65 ms later). Use α = 0.12°. Test 12 m with synchronized clocks, 12 m with ±250 ms, and 24 m with ±250 ms. Score unchanged and delayed reports, shifts of 25, 50, 100 and 150 m in radial distance, 10, 25 and 50 m in local height, and 150 m radial and 25 m vertical changes each with 200 ms delay. Alternate signs across draws. A pure vertical shift can have a real small effect on slant distance and vice versa. Account for that projection in scoring.

Require three successive same-sign exclusions of zero. Preserve the first response and separately measure the fixed packet 20 (about four seconds after onset). Audit the true target direction, runway membership, motion and noise budgets only after evaluating all bounds. A signed result receives credit only if all three packets meet the assumptions. Check containment on every supported packet. Report the raw responses, supported responses, unsupported responses and omissions, delay to first response, and the width of the intervals. First-response times are on the exposure clock. No visual identity, full position estimate or error cause follows from these checks.

## Reproduction

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddMinutes(20).ToString("o")
python -m unittest airwatch.test_runway_bounds airwatch.test_runway_camera
python -m airwatch.runway_stress
python -m airwatch.runway_camera "$r/Cadence836" "$r/Runway911" --until $until
python -m airwatch.runway_report "$r" --publish "$r/Runway911Tables"
python -m airwatch.check_runway
```

The static grid is archived [separately](RUNWAY_RESULTS.md). Regenerating the camera comparisons requires the frozen local optical tracks. The receiver does not inspect the hidden identity annotations. For the delayed arms the extra radial offset follows the earlier effective direction. A strict synchronized assumption is marked unsupported whenever the injected clock shift exceeds the allowance, even if the target hardly moves.
