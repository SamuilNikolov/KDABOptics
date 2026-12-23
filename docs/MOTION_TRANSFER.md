# Does the motion correction transfer to unseen sensor errors?

[Motion916](MOTION_FIT_RESULTS.md) improved the aggregate result. Almost all of the incremental gain over the aligned average came from a single combined setting. Test the **Persistent** vector without changing any release, split or level estimate. Retain **Linked** and **Aligned average** as fixed references. No adjustments, early success stops or reselection based on new outcomes.

## Sampling frame

Motion917 uses independent new analytical observations with a continuously linked optical target. Repeat the original [pass schedule](../airwatch/pass_schedule.py) using the prospective circuit sampler with replicates 30,000–30,017 for each aircraft and phase (720 stations). Use the original maneuver generator with replicates 30,000–30,039 per distance, aspect and speed cell (720 more). Sign alternates by replicate. Use the namespace `KDAB-motion917-transfer-v1` for sensor and maneuver draws. Independently key replacement innovations by the same namespace, station and a separate label. No earlier station measurements are inputs.

The six paired settings below share the original 5 Hz timing and Gaussian innovations at each station. Use the existing [measurement model](../airwatch/pass_measurements.py), with an exposure at the next 30 Hz time and clock jitter clipped at ±120 ms. Position scales are metres per coordinate. Optical scales and fixed alignment are degrees. Correlations refer to 200 ms. Only Nominal repeats a complete development profile.

| Setting | Position | Correlation | Sight | Correlation | Alignment | Jitter SD |
|---|---:|---:|---:|---:|---:|---:|
| nominal | 3 | 0.9 | .02 | 0 | .015 | 0 ms |
| short | 4 | .25 | .03 | .3 | .02 | 0 ms |
| middle | 4.5 | .78 | .045 | .8 | .02 | 25 ms |
| long | 5 | .96 | .05 | .9 | .025 | 55 ms |
| rough | 7 | .93 | .08 | .97 | .035 | 75 ms |
| replacement | 4 to 7 | .85 | .035 | .6 | .02 | 35 ms |

Replacement retains the same motion jitter throughout. Replace only the position noise process at the intervention with an independent realization at the higher scale. Apply this to its matched controls too.

For each setting, run no delay and 200 ms delay introduced at the intervention. Keep control, lateral and vertical steps at 15, 25 and 50 m, sloped and oblique steps at 25 m, and a 150 m radial control. The unmodified `cautious14_raw18` policy receives measured input only. For a released jump or block use the 18 measurements ending at its release. Include the measured exposure timestamps. Never use the true axis, intervention time, error model or spatial geometry to fit a vector or to choose its method. Score the first indication after onset only. Use the original rolling vector at any level release. All three estimates must share every release and agree exactly on schedule and controls.

## Endpoints fixed before sampling

Use the [confirmation definition](RELEASE_CONFIRMATION.md) of prompt accuracy. Require quiet prehistory and matched control, correctly signed first indication by 2 seconds, and at most 5 m Euclidean error against the ideal optical projection of the spatial perturbation at release. Retain every scheduled station in the denominator. The unchanged and radial arms use raw indications for descriptive checks. No claim about the cause of any discrepancy follows from these tests.

Compare Persistent to **both** references on the six contrasts below. Pool the two equally sized station families for each, once per independent station. Use the existing [paired interval](../airwatch/release_precision.py) at 0.05/96 per tail, covering 12 paired contrasts with four Bernoulli counts and two tails each. A bound crossing or touching zero is inconclusive. Report all contrasts and any losses. Other settings, timing, conditional errors and family breakdowns are descriptive. Results describe these synthetic measurements only.

| Setting | Delay | Step |
|---|---:|---|
| nominal | 0 ms | lateral 25 m |
| short | 0 ms | vertical 25 m |
| middle | 0 ms | lateral 25 m |
| long | 0 ms | lateral 25 m |
| rough | 200 ms | sloped 25 m |
| replacement | 0 ms | vertical 25 m |

Commit the executable plan, verification code and source fingerprints before generating prospective measurements. Require complete matching receipts before publication. Smoke tests must use a different namespace and development stations. This is a separate prospective study of the optional estimator. It does not replace any prior confirmation measurements.

## Reproduction

Use the source revision bound to `docs/MOTION_917.json` with the listed Python and NumPy versions. The initial freeze uses `python -m airwatch.motion_protocol --freeze` once on committed code. Reuse the committed plan for reproduction. Checking that plan requires a Git checkout. The table audit uses the standard library and requires neither the original receipt folder nor the simulator.

```powershell
python -m unittest airwatch.test_motion_transfer airwatch.test_motion_transfer_report
python -m airwatch.motion_protocol --check
$until = (Get-Date).ToUniversalTime().AddMinutes(30).ToString("o")
python -m airwatch.motion_protocol --run Results/Motion917 --until $until
python -m airwatch.motion_transfer_report Results/Motion917 --publish Results/Motion917Tables
python -m airwatch.check_motion_transfer
```

Use a new folder for a reproduction. Continuing an interrupted run rechecks the input hashes and all existing receipts. The worker shares the same single execution lane as the other trials and checks the deadline between stations. The publisher checks every receipt against the plan, verifies both estimated vectors against the same decision schedule as the reference, and writes a new folder only after an audit. The last command checks the repository archive.

In each intervention row, `raw` counts any response, `quiet` requires both a quiet prehistory and no post-onset indication in the matching control, and `clean_raw` requires both response and quiet. `signed`, `prompt` and `accurate` successively require positive dot product, latency at most two seconds and error at most five metres. Error and latency quantiles include only the signed cases, including late ones. Subtracting adjacent counts partitions failures by stage. Each method's gained and lost counts use the same paired stations as the named reference. Control and radial cases never receive directional credit.
