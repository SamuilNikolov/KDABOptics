"""Numerical checks at a decision cutoff, including gaps and singular designs."""
import math
import unittest

import numpy as np

from .projection_vector_ellipse_study import LIMIT, THREE, classify, decisions, fit_prefix


class Ellipses(unittest.TestCase):
    def test_gaussian_reference_and_projection(self):
        for limit, divisor in [(LIMIT, 1), (THREE, 3)]:
            self.assertAlmostEqual(divisor*math.exp(-limit/2), .05)
            v = np.eye(2)[None]
            x = np.array([[0., 4.]])
            self.assertEqual(classify(x, v, np.array([[25., 0.]]), False, limit), ['Z11'])
            self.assertEqual(classify(x, v, np.zeros_like(x), True, limit), ['X11'])

    def test_closed_boundary_and_both_signs(self):
        x = np.array([[2., 0.], [-2., 0.], [3., 0.], [-3., 0.], [7., 0.]])
        v = np.tile(np.eye(2), (5, 1, 1))
        s = np.tile([5., 0.], (5, 1))
        self.assertEqual(classify(x, v, s, False, 4.), ['Z01', 'Z01', 'P10', 'N11', 'P10'])
        with self.assertRaises(ValueError):
            classify(x, v, s, True, 4.)
        with self.assertRaises(np.linalg.LinAlgError):
            classify(x, v*0, s, False, 4.)

    def test_hole_has_two_seconds_of_decay(self):
        b = np.array([[[0., 1.], [0., 0.], [-.8, .6], [0., 0.]]])
        z = np.array([[2., np.nan, 3.6, np.nan]])
        x, corr, indep = fit_prefix(b, z, np.isfinite(z))
        np.testing.assert_allclose(x, [[2., 3.]])
        # n1=(1,0), n2=(.6,.8), estimate north=(z2-.6*z1)/.8.
        for cov, r in [(corr, .9**10), (indep, 0.)]:
            en = .6*(r-1)/.8
            nn = (1+.36-.72*r)/.64
            np.testing.assert_allclose(cov[0], 9*np.array([[1., en], [en, nn]]))

    def test_singular_no_warning_and_isolated_earlier_row(self):
        b = np.zeros((3, 12, 2))
        b[..., 1] = 1.
        b[2, 0] = [-1., 0.]
        z = np.full((3, 12), np.nan)
        z[0, :2] = z[2, 4:6] = 25.
        z[2, 0] = 0.
        keep = np.isfinite(z)
        base = np.where(keep, 0., np.nan)
        truth = np.tile([25., 0.], (3, 3, 1))
        codes = ['WXX', 'XXX', 'SWX']
        result = decisions(codes, b, z, keep, base, truth, False)
        self.assertEqual(result, [('6', 'U', '-', '-', '-'), ('unusable', '-', '-', '-', '-'),
                                  ('10', 'C', 'P10', 'P10', 'P10')])
        # Later rows with entirely different distances must leave the first decision intact.
        z[:, 8:] = 1e5
        base[:, 8:] = -1e5
        truth[:, 2] = -100.
        self.assertEqual(decisions(['WXW', 'XXQ', 'SWW'], b, z, np.isfinite(z), base, truth, False)[2],
                         result[2])
        base[2, 0] = 2.
        with self.assertRaises(AssertionError):
            decisions(codes, b, z, np.isfinite(z), base, truth, False)


if __name__ == '__main__':
    unittest.main()
