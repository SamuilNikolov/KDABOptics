"""Closeout checks for the fixed, candidate-specific exposure replay."""
import itertools
import unittest

import numpy as np

from .projection_selection_support import FIELDS, batches, counts, enumerate_rates
from .test_projection_selection import records


class ExposureSupportTest(unittest.TestCase):
    def test_all_choices_once(self):
        grid = list(batches([1, 3, 2, 1, 2], 5))
        self.assertEqual(list(map(len, grid)), [5, 5, 2])
        self.assertEqual(list(map(tuple, np.vstack(grid))),
                         list(itertools.product(*map(range, [1, 3, 2, 1, 2]))))

    def test_joint_rate(self):
        data = np.zeros((3, len(FIELDS)), int)
        data[:, 0] = [10, 20, 15]
        data[:, 1] = [4, 6, 6]
        data[:, -3] = 4
        data[:, -2] = data[:, 0]-10
        for batch in (1, 2, 4):
            out, low, high, cases = enumerate_rates([data], (10, 4), 10, lambda: None, batch)
            # Four warnings in twenty usable windows would require two different choices.
            self.assertEqual(out['low_pct'], 30.)
            self.assertEqual(out['high_pct'], 40.)
            self.assertEqual(out['high_multiplicity'], 2)
            self.assertEqual(cases['low'].tolist(), [1])
            self.assertEqual(out['gains_within_rate'], 2)
            np.testing.assert_array_equal(low, high)

    def test_availability_and_changed_membership(self):
        calls = np.ones((5, 1, 3), 'u1')
        old = calls.copy()
        old[:, 0, 0] = 0
        mask = np.array([[3, 7, 3]], 'u1')
        prior = np.array([[1, 3, 3]], 'u1')
        self.assertEqual(counts(calls, mask, old, prior)[-2:].tolist(), [1, 1])
        calls[1, 0, 2] = 2
        with self.assertRaises(ValueError):
            counts(calls, mask, old, prior)

    def test_public_totals(self):
        data = {r['metric']: r for r in records('selection_support')}
        self.assertEqual(tuple(data), FIELDS)
        old = {r['metric']: r for r in records('selection') if r['policy'] == 'recording'}
        c = data['control']
        self.assertEqual(int(c['choices']), sum(int(c[k]) for k in ('lower', 'unchanged', 'higher')))
        self.assertEqual(c['choices'], old['control']['choices'])
        self.assertEqual(c['gains_within_rate'], '0')
        for side in ('low', 'high'):
            self.assertAlmostEqual(float(c[side+'_pct']), 100*int(c[side+'_warnings'])/int(c[side+'_usable']))
            self.assertEqual(data['common_control'][side+'_total'], old['control'][side+'_total'])
        for key in old:
            self.assertEqual(data[key]['original'], old[key]['original'])
        self.assertGreater(float(c['low_pct']), 100*int(c['original'])/int(data['usable']['original']))
        for r in data.values():
            self.assertLessEqual(int(r['low_total']), int(r['peak_low']))
            self.assertLessEqual(int(r['peak_low']), int(r['peak_high']))
            self.assertLessEqual(int(r['peak_high']), int(r['high_total']))
