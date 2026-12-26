# An older state or an equal along-track displacement?

Even when two receivers capture an update at the correct instant, the underlying state can already be old. This simulation asks whether the accompanying velocity and camera motion can help. We give the two explanations identical receipt times and nearly identical reported positions.

**The best first-decision result on clean velocity was 64.16% balanced accuracy among 293 matched pairs** (paired standard error 1.43 percentage points). It used a constant acceleration fit after the initial camera response. Only 293 of 1,080 pairs qualified. Adding more flexible motion, optical constraints or a trained combination did not deliver a consistent improvement. We cannot reliably attribute the cause of a backward displacement from these observations.

[All counts and scores](metrics/pulse/age.csv) · [Fitted combination](metrics/pulse/age.json) · [Independent timestamp experiment](TWIN_CLOCK.md)

The [timing transfer and exposure study](AGE_TRANSFER.md) also tests forward changes when old data clears, with more camera samples and a separate ordinary control.

## What was observable?

A 1 Hz API polls a nominal 2 Hz source. The API delay changes by 160–640 ms. An independently timed keyed receiver helps correct that delay. Each arm has the same emission times, snapshot and receipt losses, timing jitter, position noise and optical exposures. The initial monitor uses only delivered observations. It checks the motion residual against the camera and chooses a boundary. No classifier sees an imposed onset, scenario, identity, paired response, displacement label or true time of measurement.

* **Age** makes the position and velocity state older together at the switch.
* **Spatial** keeps velocity current and adds the exact along-track component of the age shortfall at each emission. This is a time-varying, backward-only discrepancy. The signed magnitude alone cannot distinguish the two arms.
* **Chord** copies the entire old position while keeping velocity current. These inputs are identical to a position-only age error with current velocity. The experiment compares chord with joint position-and-velocity age. No classifier could distinguish chord from that identical position-only error.

A constant-velocity straight path can make the entire observation history identical. On an accelerating path, changing the state epoch can instead perturb the velocity trajectory. The experiment tests how much of that evidence survives timing noise, a persistent 1–3 m/s speed bias of either sign, or a bias that builds over two seconds. Clean retains ordinary measurement noise.

## Results

Balanced accuracy in percent, restricted to pairs where **both** arms produced a verified backward camera response after the switch. Each classifier sees only one arm at a time. First means the first response. Later uses any additional accepted samples available within 3.5 seconds. The two evaluations can share samples.

| Speed condition | Horizon | Pairs / 1,080 | Linear | Piecewise | Camera | Robust | Transverse | Learned |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Clean | First | 293 | 64.16 | 59.90 | 59.39 | 59.39 | 50.51 | 62.80 |
| Clean | Later | 293 | 58.87 | 58.70 | 61.95 | 61.95 | 49.49 | 62.63 |
| Persistent | First | 186 | 64.52 | 59.14 | 58.87 | 58.60 | 51.08 | 63.71 |
| Persistent | Later | 186 | 59.41 | 59.41 | 58.33 | 58.33 | 50.81 | 61.29 |
| Growing | First | 266 | 59.40 | 57.33 | 57.14 | 56.95 | 50.75 | 57.71 |
| Growing | Later | 266 | 57.71 | 57.89 | 58.65 | 58.65 | 50.38 | 58.27 |

**Coverage matters.** Across all 1,080 clean histories, 305 spatial cases produced a verified backward response after onset. The linear test retained 171 and called 81 age histories spatial. On the narrower 293 matched pairs it called 162 spatial histories and 79 age histories spatial. That gives (162 + 293 − 79) / (2 × 293) = 64.16%. The 89.76% paired ranking score asks only whether the spatial member receives a higher score than its age counterpart. It requires both counterfactual observations and cannot be quoted as standalone accuracy.

The CSV counts all backward age responses as potential errors, including unverified or premature responses. Only verified post-switch spatial responses earn credit. Net points divide the difference of calls by 1,080. The paired classification and ranking standard errors use a ratio influence calculation grouped over 108 timing seeds. They describe timing variability on ten reused A320neo and DA62 recordings. The 72 development seeds use 14 separate B739, C172P and DA42 recordings. The synthetic age and API changes coincide by design. Real timing distributions and causal diagnoses remain unverified.

## How the fits work

The alternative lag is the negative estimated displacement divided by observed boundary speed, clipped to ±900 ms. Fit velocities once at the corrected report epochs and once with that extra lag after the split. Positive excess cost under the older-velocity hypothesis favors a spatial explanation. The velocity-only scores still rely on the initial optical detector.

Linear fits a shared acceleration. Piecewise adds continuous linear velocity segments with regularized acceleration changes at two-second knots. Camera integrates this model analytically to each exposure and penalizes residuals perpendicular to the measured sight line along projected travel. It allows uncertainty in the last pre-split position and its epoch. Robust uses three reweighting steps with a Huber loss. Transverse removes velocity along mean travel. Learned fits regularized logistic regression to the five transformed contrasts using 990 development pairs across both horizons, with a 0.5 cutoff. These are exploratory scores without operational probability calibration.

## Reproduction

Use the local optical cache. The generator uses the same deadline, STOP and free-space checks as the timestamp experiment. Output files must be new.

```powershell
$r = 'Results/Recognition/weather'
$until = [DateTimeOffset]::UtcNow.AddMinutes(45).ToString("o")
python -m airwatch.matched_age_trials "$r/Cadence836" "$r/Matched" --until $until
python -m airwatch.age_results "$r/Matched" "$r/age.csv" --coefficients "$r/age.json"
python -m unittest airwatch.test_age_profile
```
