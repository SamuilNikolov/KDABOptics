"""Tests of optical coordinates, partial support and translation at fixed cutoffs."""
import unittest

import numpy as np

from .projection_normal_study import estimate, evaluate, measure


class OpticalNormal(unittest.TestCase):
    def setUp(self):
        self.b = np.array([[[.8, .6], [.8, -.6], [1., 0.], [1., 0.]]])
        self.use = np.ones((1, 4), dtype=bool)
        self.z = np.array([[2., -4., 1., -2.]])

    def test_rotation_and_translation(self):
        normal, ratio, original = estimate(self.b, self.z, self.use)
        np.testing.assert_allclose(normal, [[0., 1.]])
        np.testing.assert_allclose(ratio, [.9])
        self.assertAlmostEqual(original[0, 0], 3/3.6)
        self.assertGreater(abs(original[0, 0]-original[0, 1]), 1e-3)
        for dx, dy in [(25., 0.), (0., 25.), (0., -25.), (-4., 7.)]:
            moved = self.z+self.b[..., 1]*dx-self.b[..., 0]*dy
            _, _, values = estimate(self.b, moved, self.use)
            np.testing.assert_allclose(values, original+dy, rtol=0., atol=1e-12)
        rotation = np.array([[.6, -.8], [.8, .6]])
        axis, _, values = estimate(self.b@rotation.T, self.z, self.use)
        np.testing.assert_allclose(axis, normal@rotation.T, atol=1e-12)
        np.testing.assert_allclose(values, original, atol=1e-12)

    def test_rank_and_cancellation(self):
        self.b[:] = [1., 0.]
        normal, ratio, values = estimate(self.b, self.z, self.use)
        self.assertAlmostEqual(values[0, 0], .75)
        self.assertTrue(np.isnan(values[0, 1]))
        self.assertEqual(ratio[0], 1.)
        self.b[:, 2:] *= -1
        normal, ratio, values = estimate(self.b, self.z, self.use)
        self.assertEqual(ratio[0], 0.)
        self.assertTrue(np.isnan(normal).all() and np.isnan(values).all())

    def test_missing_and_later_evidence(self):
        b = np.tile(self.b, (1, 3, 1))
        z = np.tile(self.z, (1, 3))
        z[0, 1:4] = np.nan
        use = np.isfinite(z)
        seq = list(measure(['SWQ'], b, z, use))
        self.assertEqual(len(seq), 1)
        j, at, (_, _, values) = seq[0]
        self.assertEqual((j, at.tolist()), (1, [0]))
        self.assertAlmostEqual(values[0, 0], 1/np.hypot(4.4, .6))
        z[0, 8:] = 1e6
        later = list(measure(['SWW'], b, z, use))[0][2][2]
        np.testing.assert_array_equal(later, values)
        self.assertFalse(list(measure(['SQQ'], b, z, use)))
        self.assertFalse(list(measure(['XXX'], b, z, use)))

    def test_control_at_same_time(self):
        b = np.tile(self.b, (1, 3, 1))
        z = np.tile(self.z, (1, 3))
        use = np.isfinite(z)
        shift = np.full((1, 3, 2), [4., 12.])
        moved = z+4*b[..., 1]-12*b[..., 0]
        freq, samples = evaluate(['QWW'], b, moved, use, z, shift)
        self.assertEqual(freq, {('10', '1', '1'): 1})
        self.assertAlmostEqual(samples[0][0, 1], 12.)
        with self.assertRaises(AssertionError):
            evaluate(['QWW'], b, moved, use, z, -shift)
        use[0, 4:7] = False
        with self.assertRaises(ValueError):
            list(measure(['QWW'], b, z, use))


if __name__ == '__main__':
    unittest.main()
