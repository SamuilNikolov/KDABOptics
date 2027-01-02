"""Check the matched-count sign comparison without the simulation archives."""
from itertools import product
from math import comb
import unittest

from .projection_vector_span import RULES, anchored, select


class Selections(unittest.TestCase):
    def test_all_receipt_masks(self):
        tested = 0
        for mask in product((False, True), repeat=12):
            times = tuple(i for i, used in enumerate(mask) if used)
            if min(sum(mask[i:i+4]) for i in (0, 4, 8)) < 2:
                with self.assertRaises(ValueError):
                    select(times)
                continue
            tested += 1
            k, n = sum(mask[:4]), len(times)
            picks = select(times)
            self.assertEqual(tuple(picks), RULES)
            self.assertEqual(picks['early'], tuple(s for s in times if s < 4))
            self.assertEqual(picks['late'], times[-k:])
            self.assertEqual(picks['all'], times)
            expected = tuple(times[min(range(n), key=lambda r: abs(r*(k-1)-j*(n-1)))]
                             for j in range(k))
            self.assertEqual(picks['spread'], expected)
            choices = anchored(times)
            self.assertIn(expected, choices)
            self.assertEqual(len(choices), comb(n-2, k-2))
            self.assertEqual(len(set(choices)), len(choices))
            for choice in choices:
                self.assertEqual((choice[0], choice[-1]), (times[0], times[-1]))
                self.assertEqual(choice, tuple(t for t in times if t in choice))
                self.assertEqual(len(choice), k)
        self.assertEqual(tested, 11**3)

    def test_middle_tie_and_missing_packets(self):
        self.assertEqual(select((0, 2, 3, 5, 6, 8, 10, 11))['spread'], (0, 5, 11))
        self.assertEqual(anchored((0, 3, 4, 7, 9, 10)), ((0, 10),))
        self.assertEqual(select(range(12))['spread'], (0, 4, 7, 11))

    def test_invalid_times(self):
        for times in ((0, 0, 5, 6, 9, 11), (0, 3, 7, 4, 9, 10), (0, 3, 5, 6, 10, 12),
                      (0, True, 4, 5, 8, 9), (0, 1, 4., 5, 8, 9), ()):
            with self.assertRaises(ValueError):
                select(times)


if __name__ == '__main__':
    unittest.main()
