import unittest

import numpy as np

from .sky_guard import FLOOR, decide, radius, residual, stress


class SkyGuard(unittest.TestCase):
    def setUp(self):
        self.bank = np.repeat(np.array([[.5, .1+.11*i, .5] for i in range(5)])[:, None, :], 4, axis=1)

    def test_log_transform(self):
        x = np.array([.6, .5, .4])
        self.assertAlmostEqual(residual(stress(x, 'bright_warm'), x), 0.)
        self.assertGreater(residual(stress(x, 'green'), x), .01)
        self.assertAlmostEqual(residual(x*np.exp(.25), x), np.sqrt(3.)*.05)
        with self.assertRaises(ValueError):
            residual(x*0., x)

    def test_held_out_radius(self):
        np.testing.assert_allclose(radius(self.bank), FLOOR)
        self.bank[2, 0, 1] = .6
        r = radius(self.bank)
        self.assertAlmostEqual(r[2], residual(self.bank[2, 0], self.bank[2, 1]))
        self.assertAlmostEqual(r[3], FLOOR)
        with self.assertRaises(ValueError):
            radius(self.bank[:, :3])

    def test_ambiguous_colors_and_fallback(self):
        x = self.bank[2, 0]
        a, _, _ = decide(x, self.bank, radius(self.bank))
        self.assertEqual(a['both'], 'high-noon')
        b, _, _ = decide(x, self.bank, np.ones(5)*10.)
        self.assertEqual(b['agreement'], 'high-noon')
        self.assertEqual(b['unique'], 'pooled')
        self.assertEqual(b['both'], 'pooled')
        c, _, _ = decide(x*.4, self.bank, radius(self.bank))
        self.assertEqual(c['both'], 'pooled')
        with self.assertRaises(ValueError):
            decide(x, self.bank, np.zeros(1))
