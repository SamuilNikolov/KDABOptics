# How large a position shift is visible in nine seconds?

Dose866 measures the size of a sustained **position** error needed for a signed optical response. This is an analytical sensitivity sweep on an established, continuously visible single track. It does not estimate how often the image model detects a target or assigns the correct identity. The same flight path can appear in many windows.

## Direction and measurement

The horizontal displacement is a fixed east and north vector for the entire intervention. Define its angle relative to the horizontal viewing direction at the first displaced packet. At zero degrees the displacement is horizontal along that azimuth. At 90° it is sideways. Intermediate angles have both positive and negative variants. Changing the viewing angle as the aircraft moves can make these two variants behave differently. Alternating the overall sign on paired noise draws tests reversals. Three additional directions use fixed up, instantaneous lateral and instantaneous full 3D radial offsets. Only the last stays exactly along the true ray as it turns.

Each station has 16 s of earlier measurements followed by nine seconds of altered reports. The time grid uses 5 Hz jittered reports and the first 30 Hz exposure on or after each packet. One condition adds a 200 ms sampling delay after onset. Its controls have the identical delay without translation. The optical estimator receives no station labels, change time or reference position. The [Fast, Peak and nominal rules](RAPID_SCALE.md) process each report series independently. The numerical batch implementation requires continuous valid geometry and is checked against the streaming detector.

## Reading the tables

The 320 development stations use five simulated aircraft, eight onset phases and eight signed draws. Each has five matched measurement settings from the [phase study](PHASE_SENSITIVITY.md) and two clock cases. The 195 shifted trajectories and one control per setting share sensor draws. The resulting 1,881,600 rule comparisons are correlated. They do not represent independent flights, weather renders or a prospective sample.

- A paired response requires a quiet prehistory, a quiet matched control and two consecutive votes. A sign counts only when the first response has a positive dot product with the true rolling transverse vector of length at least 0.1 m. This is a half-plane test. Pure radial trials and controls receive no paired detection credit.
- A response level is the smallest **tested** shift for which at least 90% of all stations have a paired sign by a deadline at that and every larger dose. A blank means that even the largest tested dose failed that criterion. This is a descriptive proportion without interpolation or a field guarantee.
- Errors compare estimates with the exact mean of injected transverse components on identical packet timestamps. First-error percentiles are conditional on a paired response. Late errors use the median over the last four seconds regardless of alerts. Coverage requires that the joint transverse region contain the truth on all 45 post-change packets.
- The matched Fast panels split the same cases by initial range below 1 km, from 1 to below 2.5 km and at least 2.5 km. Nose, side and tail use aspect boundaries of 45° and 135°. Banked means at least 10° absolute roll. These geometry groups can differ in aircraft, phase and speed.

## Local replay

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m airwatch.dose_campaign "$r/Dose866" --until $until
python -m airwatch.dose_report "$r/Dose866" --publish "$r/Dose866Tables"
python -m unittest airwatch.test_dose_grid airwatch.test_dose_trial
```

## Results

[Response levels](metrics/dose_866/levels.csv) and [individual doses](metrics/dose_866/summary.csv) verified over 1,881,600 analytical comparisons. The table gives the smallest sustained 90% dose for the Fast rule with matched noise and no added delay, in metres. The final column counts paired signs by nine seconds at 25 m.

| Displacement | 2 s | 5 s | 9 s | 25 m signs / 320 |
|---|---:|---:|---:|---:|
| Fixed up | 25 | 15 | 15 | 320 |
| Moving lateral | 50 | 35 | 35 | 287 |
| Fixed +45° | 50 | 50 | 35 | 240 |
| Fixed along initial horizontal azimuth | — | — | — | 13 |

The 25 m lateral case missed the criterion by one station. Median time among its paired signs was 1.47 s. At 150 m along the initial horizontal azimuth only 106/320 responded, with a median true late transverse component of 7.05 m. A 150 m displacement staying exactly on each instantaneous 3D ray produced zero raw responses. This is why a small measured transverse error cannot rule out a large 3D error.

At nine seconds the matched Fast lateral level was 15 m for nose views (155 stations), 35 m for side views (78), and 25 m for tail views (87). Near and middle groups both reached 20 m versus 35 m far away. Conditional levels mix speed, geometry and aircraft class.

### Noise tradeoff

With 6 m position noise, nominal kept only 142/320 paired controls quiet. Fast kept 317/320 and reached 90% at 50 m lateral by five seconds. With 3 m noise but lower correlation (0.4 instead of 0.9), both kept 320/320 quiet. Yet Fast produced only **17/320** signed 25 m lateral responses by nine seconds and needed 50 m to reach 90%, versus 25 m for nominal. The median late transverse error was actually smaller at 1.92 m versus 3.19 m under matched noise. Higher short-term roughness can inflate the alert threshold even when averaging succeeds. The comparison motivates estimating correlation separately from position noise before selecting an adaptive rule.

Recheck with `python -m airwatch.check_dose`.
