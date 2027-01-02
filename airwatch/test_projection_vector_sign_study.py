"""Exercise the half-plane criterion and the control-only reconstruction."""
import unittest
import numpy as np

from .projection_vector_sign_study import signs


class Direction(unittest.TestCase):
    def setUp(self):
        self.control = np.zeros((5, 7))
        self.control[:, 0] = [-26., -25., 0., 25., 26.]
        self.control[:, 1] = 100.
        self.control[:, 2:4] = [3., .2]
        shift = np.array([25., 0., 0., 0., 25., 0., 0.])
        self.plus, self.minus = self.control+shift, self.control-shift

    def test_perpendicular_and_boundary(self):
        pos, neg = signs(self.control, self.plus, self.minus)
        np.testing.assert_array_equal(pos, [False, False, True, True, True])
        np.testing.assert_array_equal(neg, [True, True, True, False, False])

    def test_inconsistent_estimate_or_geometry(self):
        for j in (0, 2, 4):
            changed = self.plus.copy()
            changed[0, j] += .01
            with self.assertRaises(ValueError):
                signs(self.control, changed, self.minus)
        with self.assertRaises(ValueError):
            signs(self.control, self.plus, self.plus)
