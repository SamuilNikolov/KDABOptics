import unittest

import numpy as np

from .error_terms import components, score, signed
from .pixel_clock import GRID, RECEIPTS


class ErrorTerms(unittest.TestCase):
    def test_signed_axes(self):
        x = np.array([[3., 4.], [3., 4.]])
        a, r = signed(x, np.array([[0., .5], [.7, 0.]]))
        np.testing.assert_allclose(a, [4., 3.])
        np.testing.assert_allclose(r, [3., -4.])
        with self.assertRaises(ValueError):
            signed(x, np.zeros_like(x))

    def test_each_contribution(self):
        path = np.zeros((131, 6))
        path[:, 0] = 50*GRID
        path[:, 3] = 50
        age = np.full((1, 12), .56)
        jitter = np.full_like(age, .02)
        optical = np.zeros((1, 12, 2))
        optical[..., 0] = 50*(RECEIPTS-age)-2
        feed = np.zeros_like(optical)
        feed[..., 0] = 50*(RECEIPTS-.5-.1+jitter)+4
        valid = np.ones_like(age, bool)
        valid[0, :3] = False
        terms = components(path, optical, age, .1, jitter, feed, valid)
        self.assertTrue(np.isnan(terms[0]).all())
        np.testing.assert_allclose(terms[1:, :, 0], [[2, 3, -5, 1, 4]]*2)

    def test_ablations_preserve_support(self):
        terms = np.zeros((2, 5, 2))
        terms[0, 0, 0] = 22.
        terms[1] = np.nan
        residual = np.array([[22., 0., 1., 1.], [np.nan]*4])
        unit = np.array([[1., 0.], [np.nan]*2])
        rows = list(score(terms, residual, unit))
        self.assertEqual(rows[1]['false_off'], 1)
        self.assertEqual(rows[1]['backward_on'], 1)
        self.assertTrue(all(r['available'] == 1 for r in rows))
        self.assertEqual(rows[-1]['false_without'], 1)
