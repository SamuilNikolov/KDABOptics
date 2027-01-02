"""Synthetic tests of time gaps, changing observations and interval boundaries."""
from collections import Counter, defaultdict
import unittest

import numpy as np

from .projection_vector_ellipse_study import fit_prefix
from .projection_vector_support_study import assess, visit


class IntervalFits(unittest.TestCase):
    def setUp(self):
        self.b = np.tile([[.8, .6], [.8, -.6]], (1, 6, 1))
        self.keep = np.ones((1, 12), dtype=bool)
        self.h = np.tile([0., 25.], (1, 3, 1))
        self.values = np.array([0., -20., 20.])[:, None, None]*np.ones((3, 1, 12))
        self.codes = (['QWQ'], ['WWW'], ['WQW'])

    def solve(self):
        cells, widths = defaultdict(Counter), defaultdict(list)
        visit((self.b, self.values, self.keep, self.codes, self.h), cells, widths)
        return cells, widths

    def test_exact_endpoint(self):
        err = np.array([[0., 10.]])
        h = self.h[:, 0]
        def check(v):
            (outcome, width), = assess([err, err+h, err-h], np.eye(2)[None]*v, h, ['B'], 1.)
            self.assertEqual(width, np.sqrt(v))
            return outcome
        self.assertEqual(check(225.).left, 'Z')
        self.assertEqual(check(224.).left, 'P')
        self.assertFalse(check(100.).missed)
        self.assertTrue(check(99.).missed)
        with self.assertRaises(ValueError):
            check(0.)

    def test_elapsed_time_uses_scheduled_gaps(self):
        # Orthogonal normals give zero covariance even across a single gap. Use
        # two parallel normals and a third perpendicular one for a nonzero term.
        b = np.array([[[0., 1.], [1., 0.], [1., 0.], [0., 1.]]])
        keep = np.array([[True, True, False, True]])
        z = np.where(keep, 0., np.nan)
        _, var, _ = fit_prefix(b, z, keep)
        self.assertAlmostEqual(var[0, 0, 0], 4.5*(1+.59049**3))
        self.assertAlmostEqual(var[0, 1, 1], 9.)

    def test_later_measurements_and_rank(self):
        before, widths = self.solve()
        self.assertEqual(before[0, 0, 'nominal']['both'], 1)
        self.values[:, 0, 8:] += 120.
        after, same = self.solve()
        self.assertEqual(widths, same)
        self.assertEqual(before[0, 0, 'nominal'], after[0, 0, 'nominal'])
        self.assertEqual(before[4, 1, 'nominal'], after[4, 1, 'nominal'])
        self.assertNotEqual(before[8, 1, 'nominal'], after[8, 1, 'nominal'])
        self.b[:, 1::2, 1] = .6
        self.assertEqual(self.solve(), ({}, {}))

    def test_no_repeat_warning_or_held_value_required(self):
        self.keep[0, 8:] = False
        self.values[:, 0, 8:] = np.nan
        self.codes = (['QWX'], ['WWX'], ['WQX'])
        cells, widths = self.solve()
        self.assertIn((4, 1, 'nominal'), cells)
        self.assertNotIn((8, 1, 'nominal'), cells)
        self.assertEqual(len(widths), 4)


if __name__ == '__main__':
    unittest.main()
