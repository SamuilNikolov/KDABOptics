"""Directional and paired checks on the analytical bearing calculation."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .view_bearing import CASES, CONDITIONS, VIEWS, calculate, check, difference


class ViewBearing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tables, cls.data = calculate()
        cls.folder = Path(__file__).resolve().parents[1]/'docs'/'metrics'

    def test_support(self):
        with (self.folder/'view_geometry.csv').open(encoding='utf8') as f:
            original = list(csv.DictReader(f))
        self.assertEqual(len(original), 50)
        for before, row in zip(original, self.tables['view_bearing.csv'], strict=True):
            for key in ('condition', 'axis', 'shift_m', 'view', 'scheduled', 'usable'):
                self.assertEqual(before[key], str(row[key]))
            self.assertEqual(row['paired'], row['usable'])
            self.assertEqual(row['wrong_orientation']+row['orientation_flips'], 0)
            self.assertEqual(row['correct_sign'] is None, row['axis'] != 'right')

    def test_lost_and_single_pairs(self):
        kept = self.data['kept'].reshape(5, 10, 96, 3, 4)
        scores = self.data['signed_m']
        self.assertEqual(scores.size, 144000)
        valid = kept.sum(axis=-1) >= 2
        np.testing.assert_array_equal(np.isfinite(scores),
                                      np.broadcast_to(valid[:, :, None, None], scores.shape))
        z = self.data['distance_m']
        np.testing.assert_array_equal(np.isfinite(z), np.broadcast_to(kept[:, :, None, None], z.shape))
        self.assertTrue(np.any(kept.sum(axis=-1) == 1))

    def test_sign_and_abs_change(self):
        exact = self.data['signed_m'][CONDITIONS.index('geometry')]
        zero = exact[:, :, CASES.index(('control', 0))]
        self.assertLess(float(np.nanmax(abs(zero))), 1.e-8)
        fwd = exact[:, :, CASES.index(('along', 25))]
        right = exact[:, :, CASES.index(('right', 25))]
        for name, pos in [('along', fwd), ('right', right)]:
            neg = exact[:, :, CASES.index((name, -25))]
            np.testing.assert_allclose(neg, -pos, atol=1e-8, rtol=0.)
        # Opposite aspects lead to opposite signs even for the same forward shift.
        sign = np.where(np.isin(np.arange(10) % 4, [0, 3]), 1, -1)
        self.assertTrue((np.nanmin(fwd*sign[:, None, None, None], axis=(1, 2, 3)) > 0).all())
        self.assertGreater(float(np.nanmin(right)), 0.)
        # Each displacement contributes one of two orthogonal projections.
        self.assertLessEqual(float(np.nanmax(np.hypot(fwd, right))), 25.+1.e-8)
        self.assertGreater(float(np.nanmin(abs(fwd[:, 1]))), float(np.nanmax(abs(fwd[:, 0]))))

    def test_difference_keeps_masks_and_path_weights(self):
        # Per-path differences 2, -1 and 5, with a second valid pair on path 0 only.
        x = np.array([[[[2., 2.]], [[3., 5.]]], [[[3., np.nan]], [[2., 9.]]],
                      [[[2., 1.]], [[7., 8.]]], [[[np.nan, np.nan]], [[7., np.nan]]]])
        m = np.full(x.shape, 3, 'u1')
        m[2, 1, 0, 1] = 12
        r = difference(x, m, 0., np.array([0, 1, 0, 1]))
        self.assertEqual((r['scheduled'], r['matched'], r['contributing']), (8, 4, 3))
        self.assertEqual((r['larger'], r['smaller'], r['tied']), (2, 1, 0))
        self.assertEqual((r['pooled_m'], r['equal_path_m']), (2., 2.))
        self.assertEqual((r['omit_type_low_m'], r['omit_type_high_m']), (-1., 3.5))
        self.assertEqual((r['omit_path_low_m'], r['omit_path_high_m']), (.5, 3.5))
        # Unequal path support must not give a path extra weight.
        x[0, 1, 0] += 2
        r = difference(x, m, 0., np.array([0, 1, 0, 1]))
        self.assertEqual((r['pooled_m'], r['equal_path_m']), (3., 2.666667))
        with self.assertRaises(ValueError):
            difference(x, m, 0., np.zeros(4))

    def test_reproducibility(self):
        self.assertEqual(len(self.tables['view_bearing.csv']), len(CONDITIONS)*len(CASES)*len(VIEWS))
        self.assertEqual(len(self.tables['view_bearing_contrast.csv']), len(CONDITIONS)*len(CASES))
        check(self.folder, self.tables)
