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
