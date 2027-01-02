"""Exercise the individual fits and endpoint choices on constructed measurements."""
from collections import Counter, defaultdict
import unittest

import numpy as np

from .projection_vector_span_study import refit, visit


class SelectedFits(unittest.TestCase):
    def setUp(self):
        self.b = np.tile([[.8, .6], [.8, -.6]], (1, 6, 1))
        self.keep = np.ones((1, 12), dtype=bool)
        self.h = np.array([[0., 25.]])
        self.values = np.array([0., -20., 20.])[:, None, None]*np.ones((3, 1, 12))
        self.codes = (['QQQ'], ['WWW'], ['WWW'])

    def compute(self):
        cells, choices = defaultdict(Counter), defaultdict(Counter)
        visit((self.b, self.values, self.keep, self.codes, self.h[:, None]), cells, choices)
        return cells, choices

    def test_mask_and_rank(self):
        sets = [(0, (0, 1)), (0, (0, 2)), (0, (0, 1, 8, 11))]
        def evaluate():
            return ''.join(refit(self.b, self.values, self.keep, self.h, sets))
        self.assertEqual(evaluate(), 'BUB')
        self.values[:, 0, 3] += 500.
        self.assertEqual(evaluate(), 'BUB')
        self.values[:, 0, 1] -= 50.
        self.assertEqual(evaluate()[0], 'R')
        self.keep[0, 1] = False
        with self.assertRaises(ValueError):
            evaluate()

    def test_every_interior_choice(self):
        cells, choices = self.compute()
        self.assertEqual(set(cells), {(0, 4)})
        self.assertEqual(set(choices), {(4, 12)})
        self.assertEqual(choices[4, 12], Counter(count=1, spread=1, trials=45, success=45, always=1))
        self.b[:, 1::2, 1] = .6
        cells, choices = self.compute()
        self.assertEqual(choices[4, 12], Counter(count=1, trials=45, unavailable=45, never=1))
        self.assertEqual(cells[0, 4]['spread_u'], 1)

    def test_incomplete_or_inconsistent(self):
        self.values[1, 0, 0] = np.nan
        with self.assertRaises(ValueError):
            self.compute()
        self.keep[0, :3] = False
        self.values[:, 0, :3] = np.nan
        self.assertEqual(self.compute(), ({}, {}))

    def test_coincident_first_warning_required(self):
        self.codes[2][0] = 'QWW'
        with self.assertRaises(ValueError):
            self.compute()


if __name__ == '__main__':
    unittest.main()
