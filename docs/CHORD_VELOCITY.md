# Comparing velocity using the displacement between two optical bearings

The [instantaneous comparison](VELOCITY_SCALE.md) uses a fitted angular derivative and an assumed distance at one report. The alternative here asks whether the reported motion over a connected interval matches the change in optical direction. A longer interval can reduce sensitivity to short-lived angular errors but will also delay a response or dilute a brief change.

## What a single camera measures

Write the two endpoint locations relative to the same camera as R₀u₀ and R₁u₁, with unit sightlines u and positive distances R. Their displacement equals

```text
½ (R₀ + R₁) (u₁ − u₀) + ½ (R₁ − R₀) (u₁ + u₀).
```

Project into the plane perpendicular to u₁ + u₀. The second term vanishes exactly. This works for approaching and receding aircraft even as their distance changes. The first term still contains the **mean of the two endpoint distances**. It offers no direct measurement of the radial component. Curvature inside the interval does not invalidate the identity. The integral of a sampled velocity series can still be inaccurate during rapid maneuvers.

Average the reported ENU velocity with the trapezoidal rule using the actual packet times. Project that average into the same plane and subtract the optical displacement divided by elapsed time. The output is mean reported-minus-optical velocity in m/s along camera right and up at the bisector. Do not interpret it as body heading, absolute altitude rate, or speed at the final instant.

| Distance model | Calculation |
|---|---|
| Ray | Mean reported slant range at both endpoints |
| Span | Mean optical apparent-span distance at both endpoints |
| Span10 and Span20 | Most favorable distance within 10% or 20% of the span mean |
| Segment | Most favorable distance between the two available means |
| Free | Most favorable nonnegative distance |

Only Ray and Span give point residuals at a specified scale. The other methods minimize over their respective intervals. A small residual at the best fitting distance does not establish agreement. A discrepancy parallel to the angular movement can be absorbed into the scale. The optical span can also be wrong at both endpoints. The percent allowances are sensitivity tests with no guaranteed coverage.

## Timing and support

The packet observer uses five, ten and twenty packet intervals at 5 Hz. Every intervening report must have a valid bearing fit and velocity on the same track and epoch. A missing endpoint span removes only the scale choices that require it. A gap above 300 ms, a changed track or a moved origin restarts the history. A centered optical fit requires later imagery. A decision therefore cannot be released until the last bearing is available. Results across adjacent reports overlap.

```powershell
python -m unittest airwatch.test_chord_velocity
```
