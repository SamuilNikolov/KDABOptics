from itertools import product
from math import erfc, sqrt
from statistics import NormalDist
import unittest

from .projection_age_calibration import TABLE, evaluate, probabilities, published
from .projection_age_decision import ALPHA, DATA, FRACTIONS, SD_MS, read


class AgeCalibrationTests(unittest.TestCase):
    def test_one_observation_and_shared_offset(self):
        for sd, assumed, actual in product(SD_MS, FRACTIONS, FRACTIONS):
            one = probabilities(1, sd, assumed, actual)
            self.assertAlmostEqual(one[0], ALPHA)
            for n in range(1, 13):
                shared = probabilities(n, sd, 1, 1)
                for x, y in zip(shared, one):
                    self.assertAlmostEqual(x, y)

    def test_threshold_on_the_sum(self):
        # Build both variances from all entries of the measurement covariance
        # and integrate each tail on the scale of a sum of n timestamps.
        for n, sd, a, c in product(range(1, 13), SD_MS, FRACTIONS, FRACTIONS):
            def sum_sd(share):
                return sqrt(sum(sd**2 if i == j else share*sd**2
                                for i in range(n) for j in range(n)))
            cutoff = NormalDist(100*n, sum_sd(a)).inv_cdf(.05)
            for p, mean in zip(probabilities(n, sd, a, c), (100*n, 0)):
                self.assertAlmostEqual(p, .5*erfc((mean-cutoff)/(sum_sd(c)*sqrt(2))), places=12)

    def test_order_and_scale(self):
        for n, assumed in product(range(2, 13), FRACTIONS):
            false = [probabilities(n, 100, assumed, c)[0] for c in FRACTIONS]
            self.assertLess(false[0], false[1])
            self.assertLess(false[1], false[2])
            for sd, c in product(SD_MS, FRACTIONS):
                x, y = probabilities(n, sd, assumed, c)
                self.assertAlmostEqual(x, false[FRACTIONS.index(c)])
                self.assertGreater(y, x)
        for actual, sd in product(FRACTIONS, SD_MS):
            outcomes = [probabilities(12, sd, a, actual) for a in FRACTIONS]
            for first, last in zip(outcomes, outcomes[1:]):
                self.assertLess(last[0], first[0])
                self.assertLessEqual(last[1], first[1])

    def test_empty_intervals(self):
        with self.assertRaises(ValueError):
            evaluate([2, 0, 0], 100, 0, 1)
        result = evaluate([2, 1, 1], 100, 0, 1)
        for label in ('power', 'false'):
            self.assertAlmostEqual(result[f'conditional_{label}_pct'],
                                   2*result[f'scheduled_{label}_pct'])

    def test_manuscript_misspecification(self):
        body = (DATA.parents[1]/'paper/sections/results.tex').read_text(encoding='utf8')
        short, long = [r for r in published() if r['sd_ms'] == 100
                       and r['assumed_common'] == 0 and r['actual_common'] == 1]
        self.assertEqual((short['scheduled'], long['scheduled']), (4, 12))
        f, g = (f"{r['conditional_false_pct']:.2f}"+r'\%' for r in (short, long))
        p, q = (f"{r['conditional_power_pct']:.2f}"+r'\%' for r in (short, long))
        self.assertIn(f"{f} over four scheduled reports and {g} over twelve, "
                      "conditional on at least one receipt", body)
        self.assertIn(f"The corresponding powers were {p} and {q}", body)

    def test_supplement(self):
        rows = published()
        self.assertEqual(len(rows), 90)
        self.assertEqual([{k: str(v) for k, v in row.items()} for row in rows], read(TABLE))
        body = (DATA.parent/'PROJECTION_AGE_CALIBRATION.md').read_text(encoding='utf8')
        for r in rows:
            if r['sd_ms'] == 100:
                false = r['conditional_false_pct']
                shown = '<0.001%' if false < .001 else f'{false:.2f}%'
                self.assertIn(f"| {r['scheduled']} | {r['assumed_common']:g} | {r['actual_common']:g} "
                              f"| {shown} | {r['conditional_power_pct']:.2f}% |", body)
