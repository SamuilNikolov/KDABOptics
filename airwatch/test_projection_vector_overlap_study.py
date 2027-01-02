"""Controlled pairs with fixed report times, a missing report and changed bearings."""
import unittest

import numpy as np

from .projection_vector_overlap_study import compare, exposures


class FixedPrefix(unittest.TestCase):
    def setUp(self):
        self.keep = np.zeros((1, 12), dtype=bool)
        self.keep[0, [0, 2, 5, 6]] = True
        self.xy = np.zeros((1, 12, 2))
        self.xy[0, 0] = [0., 100.]
        self.xy[0, 2] = [-100., 0.]
        self.ref = np.zeros_like(self.xy)
        self.ref[..., 1] = 1.
        self.ref[0, 2] = [-1., 0.]
        self.obs = self.ref.copy()
        self.obs[0, 0] = [.6, .8]

    def outcome(self, shift, other):
        offsets = np.full((1, 3, 2), [shift, 0.])
        comparison = compare(['WQX'], [other], [self.obs, self.ref],
                             (self.xy, self.xy+[shift, 0.]), self.keep, offsets, shift == 0.)
        return comparison[0][0]

    def test_substitute_fit_even_if_quiet(self):
        self.assertEqual(self.outcome(0., 'QWX'), ('6', 'out', 'in', 'Q'))
        self.assertEqual(self.outcome(25., 'QWX'), ('6', 'below', 'above', 'Q'))
        self.assertEqual(self.outcome(25., 'WQX'), ('6', 'below', 'above', 'W'))
        self.xy[0, [1, 5, 6]] = 1e5
        self.ref[0, 5] = [1., 0.]
        self.assertEqual(self.outcome(25., 'QQX'), ('6', 'below', 'above', 'Q'))

    def test_singular_substitute_and_changed_support(self):
        self.ref[0, 2] = self.ref[0, 0]
        self.assertEqual(self.outcome(0., 'WQX'), ('6', 'out', 'missing', 'W'))
        with self.assertRaises(ValueError):
            self.outcome(0., 'SQX')

    def test_earlier_isolated_observation(self):
        slots = np.arange(60, 420, 30)
        keep = self.keep[0].copy()
        keep[0] = False
        prefix, block = exposures('10', slots, keep)
        self.assertEqual(prefix.tolist(), [120, 210, 240])
        self.assertEqual(block.tolist(), [210, 240])
        slots[6] = 210
        with self.assertRaises(ValueError):
            exposures('10', slots, keep)


if __name__ == '__main__':
    unittest.main()
