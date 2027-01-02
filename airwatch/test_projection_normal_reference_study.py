"""Constructed first-warning quantities. No measurement archives are used."""
from collections import Counter
import unittest

import numpy as np

from .projection_normal_reference import ARMS
from .projection_normal_reference_study import compare_tails, decompose, location, precision_counts
from .pixel_clock import GRID


class ReferenceComponents(unittest.TestCase):
    def setUp(self):
        # A northward bearing gives west-positive distances. The third slot is unused.
        self.b = np.array([[[0., 1.], [0., 1.], [np.nan, np.nan]]])
        self.keep = np.array([[True, True, False]])
        self.epoch = np.array([[[-3., 200.], [-3., 400.], [np.nan, np.nan]]])
        self.exposure = self.epoch+[1., 1.]
        self.noise = np.array([[[4., 1.], [2., -1.], [0., 0.]]])
        self.offset = np.array([[[25., 0.], [0., -25.], [0., 0.]]])

    def inputs(self):
        report = self.epoch+self.noise+self.offset
        return [self.b, self.keep, np.array([-12.5]), report, self.offset,
                self.epoch, self.exposure, self.noise]

    def test_varying_shift_and_cancellation(self):
        args = self.inputs()
        # The original noise cancels the 3 m report error in the injected-only comparison.
        expected = np.array([[0., 3., 2., 1., -3., -12.5, -15.5]])
        np.testing.assert_array_equal(decompose(*args), expected)
        # Rotate all directions and positions by a quarter turn.
        for j in (0, 3, 4, 5, 6, 7):
            args[j] = args[j][..., ::-1]*[-1., 1.]
        np.testing.assert_array_equal(decompose(*args), expected)

    def test_image_and_motion_can_cancel(self):
        args = self.inputs()
        args[6] = args[5]+[5., 0.]
        np.testing.assert_array_equal(decompose(*args)[0, 1:4], [3, -2, 5])

    def test_wrong_times_and_inconsistent_reference(self):
        for j in (0, 2, 3, 4, 5, 7):
            args = [v.copy() for v in self.inputs()]
            args[j].flat[0] += 1
            with self.assertRaises(ValueError):
                decompose(*args)
        for t in (GRID[0]-.01, GRID[-1]+.01, np.nan):
            with self.assertRaises(ValueError):
                location(np.column_stack((GRID, -GRID)), np.array([t]))
        t = np.array([GRID[0], 10/3, GRID[-1]])
        np.testing.assert_allclose(location(np.column_stack((GRID, -GRID)), t), np.column_stack((t, -t)))

    def test_same_margins_need_not_mean_same_observations(self):
        ellipse = {k: {0: '6', 3: '10'} for k in ('control', 'forward', 'right')}
        tails = {k: {(0, '6'), (3, '10')} for k in ARMS}
        self.assertEqual(compare_tails(tails, ellipse), Counter({'6': 1, '10': 1}))
        for different in ({(0, '6'), (1, '10')}, {(0, '10'), (3, '6')}):
            with self.assertRaises(ValueError):
                compare_tails(dict(tails, left=different), ellipse)
        with self.assertRaises(ValueError):
            compare_tails(tails, dict(ellipse, control={0: '10', 3: '6'}))

    def test_near_boundary_requires_numerical_review(self):
        for estimate, error, ratio in ((8, 5, 1), (12, 4+1e-10, 1), (7, 1, .6), (0, .3, 1),
                                       (2, 0, 0), (12, 1, 1.01), (3, np.nan, 1)):
            with self.assertRaises(ValueError):
                precision_counts(Counter(), *[np.array([x]) for x in (estimate, error, ratio)])
        counts = Counter()
        precision_counts(counts, np.array([4.7, -4.7]), np.array([.6, -.6]), np.array([1., 1.+1e-15]))
        self.assertEqual([counts[k, 'both'] for k in (0, 100, 200)], [2, 2, 0])
