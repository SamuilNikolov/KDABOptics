import unittest

import numpy as np

from .rear_rank import choose, learn


class RearRank(unittest.TestCase):
    def setUp(self):
        self.x = np.array([[.9, 0., 0., .1, 1.], [.9, 0., 0., .8, 1.]])
        self.y = np.array([False, True])
        self.row = 'a', 4, self.x, self.y

    def test_folds_and_repeats(self):
        for train, test in [('a', 'a'), ('b', 'a')]:
            with self.assertRaises(ValueError):
                learn([self.row], train, test, 'appearance')
        with self.assertRaises(ValueError):
            learn([self.row, self.row], 'a', 'b', 'contrast')

    def test_order_and_missing_success(self):
        records = [self.row, ('a', 5, self.x, np.zeros(2, bool))]
        w, frames = learn(records, 'a', 'b', 'contrast')
        self.assertEqual(frames, [4])
        self.assertEqual(choose(self.x, w), 2)
        self.assertEqual(choose(self.x[::-1], w), 1)
        self.assertEqual(choose(np.ones_like(self.x), w), 1)
