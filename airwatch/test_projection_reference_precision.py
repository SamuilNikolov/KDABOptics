"""Verify the decisions using exact endpoints and fixed bearings."""
from fractions import Fraction as Q
import unittest

from .projection_reference_precision import BUDGETS, RADII_CM, classify


def direct(measured, lo, hi):
    # Absolute error is convex. Test endpoints and the minimum on the interval.
    if max(abs(lo), abs(hi)) <= 5:
        relation = 'within'
    elif lo > 5 or hi < -5:
        relation = 'outside'
    else:
        relation = 'unresolved'

    def winner(e):
        target = measured-e
        if abs(measured-target) == abs(target):
            return 'tie'
        return 'measured' if abs(measured-target) < abs(target) else 'zero'

    a, b = map(winner, (lo, hi))
    return relation, a if a == b else 'unresolved'


class FixedComparison(unittest.TestCase):
    def test_closed_tolerance_strict_win(self):
        for s in (-1, 1):
            self.assertEqual(classify(s*10, s*4, 1, 100), ('within', 'unresolved'))
            self.assertEqual(classify(s*10, s*6, 1, 100), ('unresolved', 'unresolved'))
            self.assertEqual(classify(s*10, s*5, 1, 0), ('within', 'tie'))
            self.assertEqual(classify(s*10, s*7, 1, 100), ('outside', 'zero'))
            self.assertEqual(classify(s*10, s*3, 1, 100), ('within', 'measured'))
        self.assertEqual(classify(0, 0, 1, 500), ('within', 'tie'))
        self.assertEqual(classify(0, 0, 1, 501), ('unresolved', 'tie'))

    def test_same_reference_used_for_both_errors(self):
        # A reference error that pushes one estimate away from the target
        # can move the other in the same direction. Do not mix endpoints.
        self.assertEqual(classify(2, -4, 1, 200), ('unresolved', 'measured'))
        self.assertEqual(classify(2, 0, 1, 100), ('within', 'unresolved'))
        self.assertEqual(classify(2, 0, 1, 50), ('within', 'measured'))

    def test_radius_and_displaced_centers(self):
        # Bearings (3/5, ±4/5) give ratio 3/5. Moving both reference
        # centers along their own normals attains the endpoints.
        bearings = ((Q(3, 5), Q(4, 5)), (Q(3, 5), Q(-4, 5)))
        length = sum(x for x, _ in bearings)
        rho = Q(3, 5)
        for s in (-1, 1):
            displacements = [(-s*y*rho, s*x*rho) for x, y in bearings]
            offsets = [x*v-y*u for (x, y), (u, v) in zip(bearings, displacements, strict=True)]
            self.assertEqual(sum(offsets)/length, s)
        error, ratio = 4, length/2
        self.assertEqual(classify(12, error, ratio, 60), direct(12, 3, 5))
        self.assertEqual(classify(12, error, ratio, 120), direct(12, 2, 6))
        self.assertEqual(classify(12, error, ratio, 60), ('within', 'measured'))
        self.assertEqual(classify(12, error, ratio, 120), ('unresolved', 'unresolved'))

    def test_exact_grid_and_nested_decisions(self):
        self.assertEqual(BUDGETS, tuple(sorted({r*k for r in RADII_CM for k in (1, 2)})))
        for ratio in (Q(1), Q(3, 5), Q(1, 10)):
            for measured in (-16, -5, -1, 0, 1, 5, 16):
                for i in range(-24, 25):
                    error, last = Q(i, 2), None
                    for budget in BUDGETS:
                        half = Q(budget, 100)/ratio
                        observed = classify(measured, error, ratio, budget)
                        self.assertEqual(observed, direct(measured, error-half, error+half))
                        if last:
                            for old, new in zip(last, observed, strict=True):
                                self.assertIn(new, (old, 'unresolved'))
                        last = observed

    def test_invalid_budget_or_direction(self):
        for args in ((1, 0, 1, -1), (1, 0, 1, True), (1, 0, 0, 0), (1, 0, 1.01, 0),
                     (False, 1, 1, 50), (1, float('nan'), 1, 0), (float('inf'), 0, 1, 50)):
            with self.assertRaises(ValueError):
                classify(*args)


if __name__ == '__main__':
    unittest.main()
