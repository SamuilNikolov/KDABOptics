# Can three runway features distinguish a moving reference from descent?

The [two-feature check](SURFACE_REFERENCE.md) can miss a change when the green edge and dark pavement band move together. A third stripe provides a test if it stays fixed and visible. **The real approach did not meet that requirement.** The bright line is visible during parts of rollout, but our detector found no qualified stripe in the 32 approach frames. The stricter analysis withheld every height and crossing time.

[Real frame counts](metrics/stripe_field.csv) · [Synthetic results](metrics/stripe_trials.csv) · [Pixel check](../airwatch/stripe_reference.py) · [Experiment](../airwatch/stripe_trials.py)

## What the detector checks

Use the same side-on 960 × 180 pixel strips, tires, wheel scale, approximate aspect and manually chosen approach and rollout intervals as the [clearance analysis](FLARE_RULER.md). Follow the green boundary slope across the central 912 columns. Seek a bright median profile peak 28–76 pixels below the edge that exceeds both shoulders seven pixels away by at least 26 grayscale levels. It must be at least ten pixels below the dark band. Multiple candidate peaks more than five pixels apart, insufficient room in the image or a missing band prevent a measurement.

The decision checks changes in the two apparent separations from the green edge. As before, require at least eight approach and five rollout checks, a median change of at most 0.075 m and within-window median absolute deviations of at most 0.05 m. Exclude individual differences greater than 0.12 m from the approach median. Refit the tire descent only on the intersection of surviving samples, again requiring eight and five. The stripe is a veto. No stripe position enters the tire height calculation. The test is retrospective and shares the same scale and edge model across features.

The bright line near the grass in early real frames lies much closer to the green edge than this search window. We did not assume it was the stripe seen farther down the image later. Neither is surveyed. With the original fixed threshold, the additional feature had 0/32 qualifying approach frames and 6/7 rollout frames. Shifting the rollout window five frames later gave 0/32 and 7/7. The earlier two-feature rule released 19 approach heights on each of these references. Here there is no independent confirmation for those heights. This negative result applies to the selected crop and feature definition. It does not establish that no better landmark exists.

## Controlled imagery

Each condition reuses 12 new random draws. Each draw has 20 approach and nine ground images. A projected bright line is stationary on the ground 24 m to the camera side of the tire path unless deliberately changed. It is rendered before wheel occlusion, blur, noise and weather effects. We used one separate development draw to check the implementation. The real frames informed the search region. These simplified targets do not establish a survey tolerance or provide an estimate of error on real landings.

In the joint failure case the grass edge moves 7 m and the dark band moves 5.7 m during rollout. In the shared case, the bright stripe also moves 4.6 m. The different distances yield similar apparent motion through perspective. The shared case is a deliberate counterexample. A third landmark can establish consistency only if its location is independently known.

| Scenario | Two-feature fits / 12 | Three-feature fits / 12 | Released heights / 240 | 95th percentile absolute height error | Median absolute crossing error |
|---|---:|---:|---:|---:|---:|
| Clear | 12 | 12 | 236 | 4.3 cm | 5.2 ms |
| Changing zoom | 12 | 12 | 238 | 3.9 cm | 6.6 ms |
| Rain streaks | 12 | 12 | 228 | 4.1 cm | 9.6 ms |
| Glare ramp | 12 | 12 | 238 | 4.4 cm | 9.4 ms |
| Intermittent obstruction | 12 | 12 | 155 | 3.9 cm | 7.1 ms |
| Edge and band move | 12 | 0 | 0 | — | — |
| All three move | 12 | 12 | 238 | 12.7 cm | 86.6 ms |
| Stripe missing throughout | 12 | 0 | 0 | — | — |
| Stripe disappears on rollout | 12 | 0 | 0 | — | — |
| Second stripe appears on rollout | 0 | 0 | 0 | — | — |

A stationary stripe caught the joint change in **12/12** trials. The earlier rule accepted all 12 with 86.6 ms median absolute crossing error. Moving the stripe with the other two references restored that error despite apparent agreement. In the duplicate case, the competing bright feature also prevented the earlier detector from returning fits. The stricter method deserves no credit for that rejection. Errors are conditional on released measurements. A missing estimate has no error score.

For field collection, keep a physically identified, surveyed runway reference visible in the approach and the ground interval. Record the original resolution, exposure timestamps, focal setting and camera pose. A short ruler for clearance near touchdown cannot supply altitude over the earlier sky segment or independently validate radio time.

## Reproduction

The public checker uses Python's standard library. The simulation uses OpenCV and NumPy. The last command expects a new output file.

```powershell
python -B airwatch/check_stripe.py
python -B -m unittest airwatch.test_stripe_reference airwatch.test_surface_reference
python -B -m airwatch.stripe_trials Results/stripe.csv --start 4011 --runs 12
```

The [field function](../airwatch/stripe_trials.py) needs local frame strips, frame times, the same approximate aspect schedule, gear track, approach interval and rollout windows used for the [earlier reference test](SURFACE_REFERENCE.md#reproduction). Only aggregate results are published. The public checker compares the original release counts and statuses for all eight real-frame configurations.
