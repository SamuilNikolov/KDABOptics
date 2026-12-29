import unittest

import numpy as np

from .acquisition import reason, transformed


class Acquisition(unittest.TestCase):
    def test_rotation_can_move_a_center_offscreen(self):
        m = np.tile(np.eye(3), (4, 1, 1))
        m[0, 0, 2] = 1.
        m[2, 1, 2] = -1.
        m[3, 2, 2] = -1.
        uv = np.array([[99., 4.], [99., 4.], [50., 0.], [20., 20.]])
        self.assertEqual(transformed(uv, m, 100, 50).tolist(), [False, True, False, False])
        with self.assertRaises(ValueError):
            transformed(uv, m[:2], 100, 50)

    def test_reasons_are_exclusive(self):
        def status(**kw):
            d = dict(present=True, inside=True, ready=True, a=True, b=True, selected_a=True,
                     candidate=3, selected_b=3, near=True)
            return reason(**(d | kw))
        self.assertEqual(status(), 'locked')
        self.assertEqual(status(present=False, inside=False), 'no_image')
        self.assertEqual(status(a=False, b=False), 'neither')
        self.assertEqual(status(b=False, candidate=None), 'no_b')
        self.assertEqual(status(near=False), 'wrong_pair')
        self.assertEqual(status(candidate=4), 'other_b')
        self.assertEqual(status(candidate=None), 'rejected')
        self.assertEqual(status(selected_a=False), 'other_a')
        self.assertEqual(status(ready=False), 'registration')
