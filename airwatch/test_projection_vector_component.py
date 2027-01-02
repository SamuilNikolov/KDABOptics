"""Test the component analysis on fixed designs and on exact boundaries."""
from math import exp, isclose
from statistics import NormalDist
import unittest

from .projection_vector_component import MULTIPLIER, REGIONS, band, peak_range, probability


class FixedDesign(unittest.TestCase):
    def test_multipliers(self):
        ellipse, component = MULTIPLIER['ellipse'], MULTIPLIER['component']
        self.assertAlmostEqual(1-exp(-ellipse**2/2), .95)
        self.assertAlmostEqual(2*NormalDist().cdf(component)-1, .95)
        self.assertAlmostEqual(component, 1.959963984540054)
        self.assertGreater(ellipse, component)
        self.assertGreater(2*NormalDist().cdf(ellipse)-1, .98)

    def test_nested_regions(self):
        for sd in (.01, 1., 9., 11., 13., 100.):
            for e in range(-65, 66):
                a, w = band(e, sd, 'ellipse')
                b, v = band(e, sd, 'component')
                self.assertEqual(a.point, b.point)
                self.assertLess(v, w)
                self.assertLessEqual(a.missed, b.missed)
                for x, y in ((a.right, b.right), (a.left, b.left)):
                    if x != 'Z':
                        self.assertEqual(x, y)
        self.assertTrue(band(0, 11., 'ellipse')[0].wide)
        self.assertFalse(band(0, 11., 'component')[0].wide)

    def test_probability_uses_one_shared_error(self):
        for rule in REGIONS:
            c = MULTIPLIER[rule]
            self.assertAlmostEqual(probability(25/c, rule), 0.)
            self.assertEqual(probability(30/c, rule), 0.)
            for sd in (2., 6., 10., 11., 20., 100.):
                x = 25-c*sd
                ref = NormalDist(0, sd)
                p = probability(sd, rule)
                self.assertTrue(isclose(p, max(0., ref.cdf(x)-ref.cdf(-x)), abs_tol=1e-14))
                low, high = peak_range(round(c*sd, 3), rule)
                self.assertLessEqual(low, p)
                self.assertLessEqual(p, high)

    def test_invalid(self):
        for x in (0., -1., float('nan'), float('inf')):
            for fn in (peak_range, probability):
                with self.assertRaises(ValueError):
                    fn(x, 'component')
            with self.assertRaises(ValueError):
                band(0, x, 'ellipse')
        for fn in (peak_range, probability):
            with self.assertRaises(ValueError):
                fn(10., 'selected')
        with self.assertRaises(ValueError):
            peak_range(.0004, 'ellipse')
