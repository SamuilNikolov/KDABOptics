"""One fixed camera translation across matched windows."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_direction import CARDINALS, CIRCLE, COUNTS, directions, summarize, sweep


class Direction(unittest.TestCase):
    def test_tangent_and_coincident(self):
        x = np.array([[4., 0.], [6., 0.]])
        row = sweep(x)
        self.assertEqual(row['stable'], 1)
        self.assertEqual(row['original'], 1)
        self.assertEqual(row['total'][0], 2)
        self.assertTrue(np.all(row['total'][1:] == 1))
        self.assertFalse(sweep(x, x)['total'].any())
        # Quiet control is strict, including at a direction of tangency.
        self.assertEqual(sweep(x[:1], x[1:])['total'][0], 0)
        self.assertEqual(sweep(x[:1], x[1:])['total'][1], 1)

    def test_shared_direction(self):
        # Both warn originally. Either can disappear, but never both.
        x = np.array([[5., 0.], [-5., 0.]])
        r = sweep(np.zeros_like(x), x)
        self.assertEqual(r['stable'], 0)
        self.assertEqual(min(r['total']), 1)
        self.assertEqual(max(r['retained']), 2)
        self.assertEqual(r['introduced'].max(), 0)
        self.assertEqual(r['total'][-1], 1)
        self.assertTrue(np.all(r['angles'] < CIRCLE))

    def test_noncardinal_and_unequal_extrema(self):
        x = np.array([[4.95, 0.], [-5.05, 0.], [2.4, 3.2]])
        r = sweep(x)
        angles = r['angles']
        self.assertTrue(np.all(np.diff(angles) > 0.))
        for phi in CARDINALS:
            self.assertIn(phi, angles)
        self.assertGreater(len(angles), 8)
        shifts = np.stack((np.cos(angles), np.sin(angles)), axis=1)
        counts = (np.linalg.norm(x[:, None]+shifts, axis=2) >= 5.-1.e-12).sum(axis=0)
        np.testing.assert_array_equal(r['total'], counts)
        self.assertGreater(r['total'].min(), r['introduced'].min()+r['retained'].min())

    def test_missing_and_group_weights(self):
        r = sweep(np.empty((0, 2)))
        self.assertEqual(len(r['angles']), 8)
        r['valid'] = np.zeros(2, bool)
        s = sweep(np.array([[6., 0.], [0., 6.]]))
        s['valid'] = np.ones(2, bool)
        out = list(summarize('profile', 'clock', ('control', 0), [1, 2, 2], [r, s, s]))
        self.assertEqual(out[0]['support'], 4)
        self.assertEqual(out[0]['scheduled'], 6)
        self.assertEqual(out[0]['min'], 4)
        self.assertEqual(out[0]['min_equal_pct'], 50.)
        self.assertEqual(out[0]['min_omit_low_pct'], 0.)
        self.assertEqual(out[0]['min_omit_high_pct'], 100.)
        self.assertEqual(out[2]['max'], 0)

    def test_invalid_inputs(self):
        for x in [np.ones(2), np.ones((1, 3)), np.array([[np.nan, 0.]])]:
            with self.assertRaises(ValueError):
                directions(x)
        with self.assertRaises(ValueError):
            sweep(np.ones((1, 2)), np.ones((2, 2)))
        with self.assertRaises(ValueError):
            directions(np.array([[5., 0.], [5., 1.e-10]]))

    def test_public_intersection(self):
        root = Path(__file__).resolve().parents[1]/'docs/metrics'

        def index(r):
            return r['profile'], r['clock'], r['axis'], r['shift_m']

        with (root/'projection_alignment.csv').open(encoding='utf8') as f:
            earlier = {index(r): r for r in csv.DictReader(f) if float(r['budget']) == 1}
        with (root/'projection_direction.csv').open(encoding='utf8') as f:
            rows = list(csv.DictReader(f))
        data = {(index(r), r['count']): r for r in rows}
        self.assertEqual(len(data), len(rows))
        self.assertEqual(len(data), 60)
        self.assertEqual(len(earlier), 20)
        for k, ref in earlier.items():
            total, kept, added = [data[k, label] for label in COUNTS]
            for row in (total, kept, added):
                for a, b in [('support', 'nominal_support'), ('original', 'nominal'),
                             ('invariant', 'translation_only'), ('scheduled', 'scheduled')]:
                    self.assertEqual(row[a], ref[b])
                self.assertLessEqual(int(row['max']), int(row['support']))
                for name in ('min', 'max'):
                    self.assertLessEqual(float(row[name+'_omit_low_pct']), float(row[name+'_equal_pct']))
                    self.assertLessEqual(float(row[name+'_equal_pct']), float(row[name+'_omit_high_pct']))
            for col in ('right', 'down', 'left', 'up'):
                self.assertEqual(int(total[col]), int(kept[col])+int(added[col]))
                for row in (total, kept, added):
                    self.assertLessEqual(int(row['min']), int(row[col]))
                    self.assertLessEqual(int(row[col]), int(row['max']))
            self.assertLessEqual(int(kept['max']), int(ref['nominal']))
            self.assertGreaterEqual(int(kept['min']), int(ref['translation_only']))
            self.assertGreaterEqual(int(total['min']), int(kept['min'])+int(added['min']))
            self.assertLessEqual(int(total['max']), int(kept['max'])+int(added['max']))
