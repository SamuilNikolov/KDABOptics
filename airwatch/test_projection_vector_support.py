"""Check sign support and projected coverage independently of the archived evidence."""
from fractions import Fraction
from itertools import product
import unittest

from .projection_vector_support import Result, classify


class ClosedEndpoints(unittest.TestCase):
    def test_exact_grid(self):
        for i, j in product(range(-120, 121), range(81)):
            e, w = Fraction(i, 2), Fraction(j, 2)
            result = classify(e, w)
            self.assertEqual(result.point == 'B', -25 < e < 25)
            self.assertEqual(result.right == result.left == 'P', abs(e)+w < 25)
            self.assertEqual(result.missed, not e+25-w <= 25 <= e+25+w)
            self.assertEqual(result.missed, not e-25-w <= -25 <= e-25+w)
            self.assertEqual(result.right == 'Z', abs(e+25) <= w)
            self.assertEqual(result.left == 'Z', abs(e-25) <= w)
            self.assertEqual(result.wide, w >= 25)
            self.assertEqual(result.left, classify(-e, w).right)

    def test_boundary_and_magnitude(self):
        self.assertEqual(classify(0, 25), Result('B', 'Z', 'Z', True, False))
        self.assertEqual(classify(10, 15), Result('B', 'P', 'Z', False, False))
        self.assertEqual(classify(-25, 0), Result('L', 'Z', 'P', False, True))
        self.assertEqual(classify(12, 12), Result('B', 'P', 'P', False, False))
        self.assertEqual(classify(15, 5), Result('B', 'P', 'P', False, True))
        self.assertEqual(classify(50, 20), Result('R', 'P', 'N', False, True))

    def test_invalid(self):
        for v in [(1, -1), (0, 1, 0), (float('nan'), 0), (1, float('inf')), (1, 1, -4)]:
            with self.assertRaises(ValueError):
                classify(*v)


if __name__ == '__main__':
    unittest.main()
