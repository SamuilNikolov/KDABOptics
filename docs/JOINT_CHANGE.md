# Distinguishing a jump from a slow position error

## Development question

An error that persists for many reports can look like a displacement even when successive packets look smooth. At 200 ms separation, both a 3 m process with correlation 0.9 and a 6 m process with correlation 0.975 have an increment variance of 1.8 m² per axis. Their absolute errors differ by a factor of two. Calibrating from roughness alone can miss this distinction.

Joint875 repeats every [Persistent873](PERSISTENT_DIRECTION.md) control circuit including gaps. The comparison has two independent **criteria**, both using the same measurements. Their probabilities must not be multiplied. All arms use a linked optical track and 5 Hz reports. Changes reset on a missing packet, an optical gap, or an identity epoch change.

## Level and change

1. **Peak** retains the original two consecutive votes against a two-second optical mean and a ±250 ms common timing allowance.
2. **Floor** also requires both votes to exceed a second radius. This uses 4.75 times the standard deviation of the mean under a 6 m per-axis exponential covariance with correlation 0.975 at 200 ms. Independent optical and calibration terms remain unchanged. Compute both radii on the actual uneven timestamps. This stress assumption is a design choice. No calibrated confidence level follows from it.
3. **Change candidates** retain every Floor vote. They can also respond to a single nine-packet quadratic [step contrast](REPORT_STEPS.md) with six reports before and three after its proposed onset. No ground truth, adjacent peak search or known onset enters the fit. Project away up to ±250 ms of fitted motion. Divide the remaining report jump by its nominal standard deviation times the larger of fit scatter and Peak inflation. Separately require a large enough optical contrast and agreement within the larger of three nominal report standard deviations and 35% of the fitted full jump.
4. **Joint candidates** also retain Floor. For the change branch require two successive optical level votes as well as the jump. Each endpoint can use any qualifying fit from the last eight reports including the current one. Its measured transverse change must point in the same direction as the current optical mean, with cosine above 0.7. Retain the latest qualifying onset when several pass. A level alone cannot use an expired fit.

| Rule | Minimum guarded report score | Minimum optical change score | Additional two-vote requirement on change branch |
|---|---:|---:|---|
| Change5 | 5 | 4 | None |
| Change4 | 4 | 3 | None |
| Joint5 | 5 | 4 | Nominal ×4 |
| Joint4 | 4 | 3 | Nominal ×4 |
| Joint soft | 4 | 3 | Nominal ×2.5 |
| Joint3 | 3 | 3 | Peak ×4 |

The optical and report contrasts share the reported positions. A strong contrast is evidence about a discontinuity in the report history, not an independent 3D fix. A sustained bias present from acquisition, gradual drift or a gap at onset can remove that evidence. The level channel remains available. A purely radial change is an important negative control for transverse claims.

## Controls and reproducibility

Runs use the same 1,500 analytical circuits with 15 error conditions, 20 coupled seeds per aircraft and five trajectories. The batch implementation checks Peak episode counts, active samples, clusters and measured coverage against the previous receipts. Tests compare every decision with the packet observer across block boundaries, late changes, gaps and new epochs. A cluster begins when the preceding episode start was more than ten seconds earlier.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(1).ToString("o")
python -m unittest airwatch.test_joint_change airwatch.test_joint_controls
python -m airwatch.joint_controls "$r" "$r/Joint875" --until $until
python -m airwatch.joint_control_report "$r" "$r/Joint875" --publish "$r/Joint875Tables"
python -m airwatch.check_joint_controls
```

## Sensitivity and quantification protocol

Joint876 uses the same 5,120 analytical station and error combinations as [Sustained874](PERSISTENT_DIRECTION.md). A signed response always requires a quiet control, no early response, an observable rolling transverse target and a positive dot product with it. No later response repairs the first. Keep every original Peak time, direction check and follow-up estimate unchanged.

The initial indication and the measurement of the displacement are distinct. A step can trigger before a two-second mean has settled. At each first response with an eligible change fit, evaluate three estimates against the **first altered packet**.

* Compare the optical step estimate and the current two-second optical mean with the same injected two-component transverse target at onset. The two ratios within 5 m share the same denominator.
* Compare the three-component report jump with the full injected displacement. A simultaneous clock change is an uncorrected nuisance for this measurement. This is a report estimate conditional on a locally smooth path. It cannot establish the aircraft's position along the camera ray.
* Measure onset error relative to the first changed report. Include fits with an incorrect onset. Decision delay instead uses actual exposure time from intervention, including the two post-onset reports needed by an exactly aligned fit.

The attached estimate count is a subset of signed first responses. The raw count also includes unsupported directions and nonquiet controls. A Floor response may have no fitting change. Compare first and 2.2 s follow-up mean errors separately with their contemporaneous targets. Report absent support as missing.

```powershell
python -m unittest airwatch.test_joint_sensitivity
python -m airwatch.joint_sensitivity "$r" "$r/Joint876" --until $until
python -m airwatch.joint_sensitivity_report "$r" "$r/Joint876" --publish "$r/Joint876Tables"
python -m airwatch.check_joint_sensitivity
```
