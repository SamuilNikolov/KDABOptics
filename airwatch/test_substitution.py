import unittest

import numpy as np

from .substitution import earlier_b, shifted


class Projection:
    def project(self, xyz):
        return xyz[:, :2], np.ones(len(xyz), bool)


class Substitution(unittest.TestCase):
    def test_only_replacement_b_changes(self):
        def det(track):
            return dict(track=track, anchor_px=[5., 6.], center_px=[4., 8.])
        sample = dict(slot=80, views=[[det(2)], [det(1), det(2)]])
        data = dict(samples=[sample])
        x = shifted(data, 1, (10, -20))['samples'][0]['views']
        self.assertEqual(x[0], sample['views'][0])
        self.assertEqual(x[1][0], det(1))
        self.assertEqual(x[1][1]['anchor_px'], [15., -14.])
        self.assertEqual(x[1][1]['center_px'], [14., -12.])
        self.assertEqual(sample['views'][1][1], det(2))

    def test_withheld_fit_and_age_limit(self):
        t = np.arange(180)
        history = np.column_stack((t, np.ones_like(t), 0*t, 10*np.ones_like(t)))
        history[60:, 1:] = 0.
        x = np.zeros((2, 3))
        self.assertEqual(earlier_b(Projection(), 120, x, history), .1)
        self.assertTrue(np.isinf(earlier_b(Projection(), 120, x, history[30:])))
        self.assertTrue(np.isinf(earlier_b(Projection(), 360, x, history[:60])))
