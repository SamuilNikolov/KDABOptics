"""Translation disk, control equality, missing timing choices and published paired totals."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_weight_margin import (CASES, MODES, RULES, classify, ellipse_distance, reduce_choices)


class WeightedMargins(unittest.TestCase):
    def test_distance_off_axis(self):
        # The nearest point on the 3 by 5 ellipse at its parameter angle has
        # normal proportional to (cos/3, sin/5). Test both sides of the curve.
        t = np.linspace(0., 2.*np.pi, 501)
        target = np.stack((3.*np.cos(t), 5.*np.sin(t)))
        normal = target/np.array([[9.], [25.]])
        normal /= np.linalg.norm(normal, axis=0)
        for d in (-1.1, -.99, 0., .999, 1.1):
            value = ellipse_distance(*(target+d*normal), 3.)
            np.testing.assert_allclose(value, abs(d), rtol=0., atol=1e-10)
        # On the inner vertical axis the closest point can be off axis.
        point = np.array([0., 1., 4.])
        expected = np.array([3., np.sqrt(10.-25./16.), 1.])
        np.testing.assert_allclose(ellipse_distance(np.zeros(3), point, 3.), expected)

    def test_equality_and_missing(self):
        m = np.full((1, 8), 3, 'u1')
        d = np.array([[(2., 0.), (4., 0.), (0., -4.), (0., -6.),
                       (-1.999, 0.), (0., 5.999), (3., 0.), (np.nan, np.nan)]])
        m[0, -1] = 8
        cuts = np.array([5., 3., 3., 3.])
        codes = classify(d, m, cuts)
        self.assertEqual(list(codes[-1, 0]), [0, 3, 0, 3, 4, 1, 1, 255])
        self.assertEqual(list(codes[2, 0]), [0, 3, 4, 4, 4, 4, 1, 255])
        cuts[-1] = 0.
        with self.assertRaises(ValueError):
            classify(d, m, cuts)

    def test_different_reasons_to_lose_persistence(self):
        m = np.full((len(CASES), 4), 3, 'u1')
        c = np.full((4, *m.shape), 4, 'u1')
        c[:, 1:] = 3
        c[3, 0, 1] = 0
        c[2, 2, 1] = 1
        m[3, 3] = 5
        a = np.array([0, 2])
        r = reduce_choices(m, c, a, a)
        self.assertEqual(list(r['response'][:, 3, 1, 0]), [True, True, True, False])
        self.assertEqual(list(r['response'][:, 2, 2, 0]), [True, True, True, False])
        self.assertEqual(list(r['support'][:, 3, 1]), [True, False, True, False])
        self.assertFalse(r['common'][3, 1, 0])
        self.assertTrue(r['raw'][3, 3, 1, 0])
        c[0, 0, 0] = 255
        with self.assertRaises(ValueError):
            reduce_choices(m, c, a, a)

    def test_public_reconciliation(self):
        root = Path(__file__).resolve().parents[1]/'docs/metrics'

        def read(name):
            with (root/(name+'.csv')).open(encoding='utf8') as f:
                return list(csv.DictReader(f))

        def key(r):
            return r['profile'], r['clock'], r['axis'], int(r['shift_m'])

        original = {key(r): r for r in read('projection_alignment') if float(r['budget']) == 1.}
        weight = {(*key(r), r['rule']): r for r in read('projection_weight')}
        rows = read('projection_weight_margin')
        data = {(*key(r), r['rule'], r['mode']): r for r in rows}
        self.assertEqual(len(data), len(rows))
        self.assertEqual(len(rows), 448)
        for (p, t, a, m, rule, mode), r in data.items():
            prior = data[p, t, a, m, rule, 'nominal']
            norm = data[p, t, a, m, 'norm', mode]
            self.assertIn(mode, MODES)
            self.assertIn(rule, RULES)
            self.assertEqual(r['scheduled'], '15840')
            self.assertEqual(r['nominal'], prior['response'])
            self.assertEqual(int(r['nominal']), sum(int(r[f]) for f in ('lost_margin', 'lost_support', 'response')))
            self.assertEqual(int(r['norm_gain'])-int(r['norm_loss']), int(r['response'])-int(norm['response']))
            self.assertLessEqual(int(r['response']), int(r['raw']))
            self.assertLessEqual(int(r['raw']), int(r['matched']))
            if rule == 'fixed' and a != 'up':
                col = {'time': 'timing_only', 'translation': 'translation_only'}.get(mode, mode)
                self.assertEqual(r['response'], original[p, t, a, m][col])
            if rule != 'fixed':
                earlier = weight[p, t, a, m, rule]
                self.assertEqual(prior['response'], earlier['response'])
                self.assertEqual(prior['common_response'], earlier['common_response'])
                self.assertEqual(prior['common_quiet'], earlier['common_quiet'])
                if m:
                    self.assertLessEqual(int(r['common_response']), int(r['common_quiet']))
                    self.assertEqual(r['common_quiet'], norm['common_quiet'])
                    self.assertEqual(int(r['common_gain'])-int(r['common_loss']),
                                     int(r['common_response'])-int(norm['common_response']))
