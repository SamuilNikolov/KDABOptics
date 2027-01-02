"""Separate use of one image in another history from use of the same pair."""
from collections import Counter
import unittest

import numpy as np

from .projection_shared_frames_study import collect


class FrameJoin(unittest.TestCase):
    def setUp(self):
        self.keys = [(t, 'out', 'in', 'Q', t, 'below', 'zero', 'Q', t, 'below', 'zero', 'W')
                     for t in ('6', '10')]
        self.frames = np.tile(np.arange(60, 420, 30), (2, 1))
        self.mask = np.zeros_like(self.frames, dtype=bool)
        self.mask[0, [0, 2, 4, 5]] = True
        self.mask[1, [0, 5, 6]] = True
        self.large = np.array([[True, True, False], [False, True, False]])

    def run_join(self):
        return collect(self.keys, self.frames, self.mask, self.large)

    def test_earlier_singleton_and_later_window(self):
        patterns, uses = self.run_join()
        self.assertEqual(patterns, {('6', '1', '1', '0'): 1, ('10', '0', '1', '0'): 1})
        self.assertEqual(uses, {(1, 2, 1, 1): 1, (1, 1, 1, 1): 2, (1, 0, 0, 0): 1, (2, 1, 1, 1): 1})

    def test_recordings_keep_separate_exposures(self):
        # The same numeric slot in two different recordings counts twice.
        separate = sum((collect([key], f[None], m[None], l[None])[1] for key, f, m, l in
                        zip(self.keys, self.frames, self.mask, self.large, strict=True)), start=Counter())
        self.assertEqual(sum(separate.values()), 7)
        self.assertEqual(sum(self.run_join()[1].values()), 5)

    def test_reject_duplicate_and_unusable(self):
        self.large[1, 0] = True
        with self.assertRaises(ValueError):
            self.run_join()
        self.large[1, 0] = False
        self.frames[0, 5] = self.frames[0, 2]
        with self.assertRaises(ValueError):
            self.run_join()


if __name__ == '__main__':
    unittest.main()
