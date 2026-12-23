# Release confirmation on fresh analytical draws

The [development comparison](RELEASE_GATE.md) selects one gate using only Gate901 and Gate902. Freeze the top alternative, including its eligibility flag and exact development manifests, before evaluating the two new panels. If no rule qualified, retain the first failed alternative as a stress test and explicitly report its failure. There is no second selection using confirmation data. The reference is the original Angle60. Its augmentation with the selected branch and no release requirement is a descriptive comparator.

## Sampling

* **Confirm903** uses 60 new measurement histories on each of the five fixed circuits per profile, starting at repeat 50,000 passed to the Gate901 generator. All 15 control profiles are retained. This is 62 simulated hours per setting. The same routes, timing and random inputs are paired across policies. Counts of repeated routes do not measure variability between airports.
* **Confirm904** uses 1,600 circuit stations across five models and eight phases, 40 independent replicates in every cell. Use the prospective station generator with replicates 1,000 to 1,039. The airport paths remain the existing synthetic circuits. In the maneuver family, take 90 replicates in each of the 18 distance, aspect and speed cells, or 1,620 stations, with replicates 1,000 to 1,089. Alternate perturbation sign by replicate. Allocate a new sensor and geometry namespace. Exclude no station based on recognition or agreement.
* Change the maneuver generator for transport. Retain the range, bearing, height, course and speed distributions from [Pass878](INTEGRITY_VALIDATION.md). Draw longitudinal acceleration uniformly from ±0.6 m/s², climb rate from ±5 m/s, vertical acceleration from ±0.18 m/s², sinusoidal lateral acceleration amplitude from 2–5 m/s², period from 10–16 s and uniform phase. Reject a proposed path if its bounds over −17 to +10 s are less than 300 m horizontally or 30 m vertically from the optical center. Fail the run after 128 attempts. These are kinematic tests without a model of aircraft aerodynamic feasibility.
* Reuse the nine paired Gate902 measurement profiles, two onset delays and 19 intervention arms. Use a new replacement source key. Only measured timestamps, sightlines and reported positions enter the detector. Use the intervention boundary and the right and up projections of true displacement solely to score the first output. Neither simulated rain nor image extraction is evaluated in these two panels. The target is the **observable transverse vector**, which generally omits a component of the true displacement. A 150 m shift directly along the ray is a nuisance control.

## Evaluation fixed before sampling

A prompt accurate measurement needs a quiet prehistory and matched unchanged arm, first response no later than two seconds from onset, positive dot product with the observable target, and Euclidean vector error at most five meters at first release. Keep every scheduled station in the denominator. An imprecise estimate, a late indication, contamination and silence all count as failures. Conditional times and errors use only directionally correct, clean responses. A separate raw count includes any indication after onset.

Apply the development screens again to the selected policy without retuning. In every control setting require at most 0.5 observed episode starts per scheduled hour and 0.1% active measured reports. Across every family, profile and timing arm require at most 5% raw responses for the radial-only intervention. These are observed thresholds. They are not confidence guarantees. Report failures even if the primary comparisons improve.

The following six paired comparisons against Angle60 are primary, once per station family. All other outcomes are descriptive. Larger is better for the first five, smaller for the last.

| Measurement profile | Added delay | Intervention | Metric |
|---|---:|---|---|
| Nominal | 0 | 25 m lateral | Prompt accurate |
| Short memory | 0 | 25 m lateral | Prompt accurate |
| Scale doubles | 0 | 25 m vertical | Prompt accurate |
| Combined | 200 ms | 25 m sloped | Prompt accurate |
| Independent replacement from 3 to 6 m | 0 | 25 m lateral | Prompt accurate |
| Independent replacement at 6 m | 0 | 150 m radial | Raw response |

For each contrast, form four Bernoulli counts across independent stations, representing candidate success, reference success, a paired gain and a paired loss. The cells may have different expected probabilities. For a mean probability p, the product of station moment generating functions is bounded above by `(1 − p + p exp(t))^n` by the arithmetic–geometric mean inequality. Optimizing the exponential tail bound for observed fraction f gives `exp(−n D(f || p))`, with binary relative entropy D. Invert each tail at 0.05/96, covering two tails, four counts, six contrasts and two families by a union bound. Intersect the candidate-minus-reference and gain-minus-loss bounds. This preserves at least 95% simultaneous coverage for the specified comparisons under independent station draws without treating settings as independent or pooling repeated measurements. A bound spanning zero is inconclusive. No difference is claimed outside this design.

Commit the plan and the exact source versions before the first confirmation draw. The reference tables and source hashes are part of the plan. The workers check the plan at startup, resume only matching receipt prefixes, and stop at their deadline. Do not choose the cohort size based on interim outcomes. Publish only a fully reconciled cohort.

## Running and archiving

On a new study, first commit the development archives and sources. Run `python -m airwatch.confirm_protocol` once and commit the generated `docs/CONFIRM_903_904.json` before starting either panel. Retain the original plan on a reproduction checkout. The campaign checks the Git tree, frozen plan, software versions and development ranking. Use a new output directory. To resume a partial panel, use `--mode controls` or `--mode shifts` and pass the corresponding existing panel folder directly.

```powershell
$r = "Results/Recognition/weather"
$until = (Get-Date).ToUniversalTime().AddHours(2).ToString("o")
python -m unittest airwatch.test_confirm_measurements airwatch.test_confirm_report airwatch.test_release_precision
python -m airwatch.confirm_campaign "$r" --until $until
python -m airwatch.confirm_report controls "$r/Confirm903" --publish "$r/Confirm903Tables"
python -m airwatch.confirm_report shifts "$r/Confirm904" --publish "$r/Confirm904Tables"
python -m airwatch.check_confirmation
```

The last command uses only the standard library and checks the frozen plan against the archived tables in `docs/metrics/confirm_903` and `docs/metrics/confirm_904`. The merged source inventory includes the code used to calculate the primary intervals. Record results separately from this document.
