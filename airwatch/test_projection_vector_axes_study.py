"""Small geometric and scheduling examples for the fixed-axis comparison."""
import unittest

import numpy as np

from .projection_vector_axes_study import components, evaluate, sign


class WarningAxes(unittest.TestCase):
    def setUp(self):
        self.use = np.zeros((1, 12), dtype=bool)
        self.use[0, [0, 3, 5, 6]] = True
        self.ray = np.empty((1, 12, 2))
        self.ray[:] = [1., 0.]
        self.ray[0, [0, 5]] = [.8, -.6]
        self.ray[0, [3, 6]] = [.8, .6]
        self.z = np.full((1, 12), np.nan)
        self.z[0, [0, 3, 5, 6]] = [-26., 10., -26., 10.]
        self.xy = np.zeros_like(self.ray)
        self.xy[..., 0] = 1000-50*np.arange(12)
        self.offset = np.full((1, 3, 2), [-15., 20.])

    def score(self, code='WQX', side=1):
        return evaluate([code], self.ray, self.z, self.use, self.xy, self.offset, side)[0]

    def test_exact_split_and_converse(self):
        b = np.array([[1., 0.]]*2)
        u = np.array([[-.6, .8]]*2)
        across, along, total = components(np.array([[30., 10.], [-30., -10.]]), b, u)
        np.testing.assert_allclose([across, along, total], [[8., -8.], [-18., 18.], [-10., 10.]])
        self.assertEqual(self.score()[:5], ('6', 'P', 'P', 'P', 'N'))
        self.z *= -1
        self.assertEqual(self.score()[:5], ('6', 'N', 'N', 'N', 'P'))

    def test_only_first_warning_matters(self):
        original = self.score()
        self.z[0, [5, 6]] = 1e5
        self.xy[0, 4:] *= -1
        self.offset[0, 1:] = 0.
        self.assertEqual(self.score('WWX'), original)
        self.assertEqual(self.score('QQX'), ('quiet',)+('-',)*7)
        self.z[:] = np.nan
        self.use[:] = False
        self.assertEqual(self.score('XXX'), ('unusable',)+('-',)*7)

    def test_isolated_pair_and_gaps(self):
        self.use[0, 0] = False
        self.z[0, 0] = np.nan
        self.z[0, 3] = 40.
        self.assertEqual(self.score('SWX')[:3], ('10', 'P', 'N'))
        self.z[0, 0] = -9.
        with self.assertRaises(ValueError):
            self.score('SWX')

    def test_no_direction_and_boundaries(self):
        self.ray[0, 3] = self.ray[0, 0]
        self.assertEqual(self.score(), ('6',)+('U',)*7)
        self.ray[0, 3] = [.8, .6]
        self.offset[:] = [25., 0.]
        self.assertEqual(self.score(), ('6',)+('U',)*7)
        self.xy[:] = 0.
        self.assertEqual(self.score(), ('6',)+('U',)*7)
        self.assertEqual(sign(np.array([-2., 0., 2.]), 2.).tolist(), ['Z']*3)

    def test_symmetric_shift_and_control(self):
        original = self.score()
        self.z *= -1
        self.offset *= -1
        self.assertEqual(self.score(side=-1), original)
        self.offset[:] = 0.
        outcome = self.score(side=0)
        self.assertEqual(outcome[1:5], ('-',)*4)
        self.assertEqual(outcome[5:], ('N', '-', 'out'))


if __name__ == '__main__':
    unittest.main()
