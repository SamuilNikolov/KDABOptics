"""Independent construction on the shifted boundary and tests at exact tangencies."""
from fractions import Fraction as Q
from math import acos, atan2, cos, hypot, pi, sin
from random import Random
import unittest

from .view_localization import RADII, Window, sign, window


def dual(x, y, radius, threshold=5):
    """Minimize the control norm over the shifted warning region, using angles."""
    nx, ny = hypot(*x), hypot(*y)
    if nx-radius >= threshold or ny+radius < threshold:
        return False
    # First try the closest control point in the full disk.
    factor = min(1., radius/nx) if nx else 0.
    if hypot(y[0]-factor*x[0], y[1]-factor*x[1]) >= threshold:
        return True
    # Otherwise the nearest feasible point lies on the shifted warning circle.
    d = y[0]-x[0], y[1]-x[1]
    if not hypot(*d):
        return False
    c = (ny**2+threshold**2-radius**2)/(2*ny*threshold)
    aperture = acos(max(-1., min(1., c)))
    axis = atan2(y[1], y[0])
    offset = (atan2(d[1], d[0])-axis+pi) % (2*pi)-pi
    direction = axis+max(-aperture, min(aperture, offset))
    score = hypot(threshold*cos(direction)-d[0], threshold*sin(direction)-d[1])
    if abs(score-threshold) < 1e-10:
        raise ArithmeticError('use a constructed exact test at the boundary')
    return score < threshold


class Localization(unittest.TestCase):
    def test_exact_zero_radius_and_inclusive_shift(self):
        self.assertEqual(window((0, 0), (3, 4), 0), Window(False, False, False, True, True, True, True))
        self.assertEqual(window((3, 4), (5, 0), 0), Window(True, True, True, False, False, False, False))
        self.assertTrue(window((3, 0), (6, 0), 1).new_always)
        self.assertFalse(window((4, 0), (6, 0), 1).new_always)
        self.assertTrue(window((0, 0), (4, 0), 1).new_possible)
        self.assertFalse(window((6, 0), (10, 0), 1).new_possible)

    def test_same_translation_can_rule_out_new_warning(self):
        for x, y in (((5, 0), (5, 0)), ((5, 0), (4, 0)), ((2, 4), (3, 3))):
            result = window(x, y, 1)
            self.assertTrue(result.separate_possible)
            self.assertFalse(result.new_possible)
        self.assertTrue(window((5, 0), (-4, 0), 1).new_possible)
        # At radius one the two norms are exactly five at u=(1,0).
        # A slightly larger disk contains a translation toward (+1,-1)
        # from that point, reducing the control norm and increasing the other.
        tiny = Q(1, 10**55)
        self.assertTrue(window((2, 4), (3, 3), 1+tiny).new_possible)
        self.assertFalse(window((2, 4), (3, 3), 1-tiny).new_possible)
        self.assertTrue(window((2, 4), (3, 3+tiny), 1).new_possible)

    def test_rotation_and_scale(self):
        def rotate(x):
            u, v = x
            return 3*u-4*v, 4*u+3*v
        for x, y in (((0, 0), (0, 0)), ((5, 0), (-5, 0)), ((2, 4), (3, 3)),
                     ((6, 2), (4, 4)), ((4, 1), (6, 2)), ((2, 1), (6, -4))):
            for r in RADII:
                a = window(x, y, r)
                self.assertEqual(a, window(rotate(x), rotate(y), 5*r, 25))
                self.assertEqual(a, window(x[::-1], y[::-1], r))

    def test_independent_minimum_over_shifted_circle(self):
        rng = Random(752055)
        for _ in range(5000):
            x, y = ((rng.uniform(-7, 7), rng.uniform(-7, 7)) for _ in range(2))
            r = rng.uniform(.01, 4.99)
            result = window(x, y, r)
            self.assertEqual(result.new_possible, dual(x, y, r))
            self.assertEqual(result.new_always, hypot(*x)+r < 5 <= hypot(*y)-r)
            self.assertEqual(result.control_always, hypot(*x)-r >= 5)
            self.assertEqual(result.control_possible, hypot(*x)+r >= 5)
            self.assertEqual(result.new, hypot(*x) < 5 <= hypot(*y))

    def test_exact_radical_comparisons_and_invalid_inputs(self):
        for a in range(-4, 5):
            for b in range(-4, 5):
                for d in (0, 1, 2, 4, 5, 9):
                    val = a+b*d**.5
                    self.assertEqual(sign(a, b, d), (val > 0)-(val < 0))
        for x, y, r in (((4,), (0, 0), 1), ((4, 1), (0, 0), True), ((4, 1), (0, 0), -1),
                        ((0, 1), (0, 0), 5), ((0, float('nan')), (0, 0), 1)):
            with self.assertRaises(ValueError):
                window(x, y, r)


if __name__ == '__main__':
    unittest.main()
