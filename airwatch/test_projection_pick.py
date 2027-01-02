"""Independent enumeration of exposure choices and checks on the public counts."""
from collections import Counter
from itertools import combinations
import unittest

from .projection_pick import GROUPS, TABLE, count, nearest, read, validate


class ExposureTest(unittest.TestCase):
    def test_integer_half_frames(self):
        for size in range(8):
            for slots in combinations(range(85, 91+1), size):
                for tick in range(168, 181):
                    # 1/60 s ticks make midpoint ties and 50 ms endpoints exact.
                    options = [(abs(2*s-tick), s) for s in slots if s <= 90 and abs(2*s-tick) <= 3]
                    expected = min(options)[1] if options else None
                    self.assertEqual(nearest(slots, 3, tick/60), expected)
        self.assertIsNone(nearest([90], 3, 2.94999))

    def test_count_only_once(self):
        groups = {k: Counter() for k in GROUPS}
        count(groups, [(74, 75, 74.5/30), (105, 104, 3.5)], (False, True, True))
        c = groups['usable_different']
        self.assertEqual([c[k] for k in ('windows', 'pairs', 'different', 'equal_distance',
                                         'earlier', 'later', 'forward_gain')], [1, 2, 2, 1, 1, 1, 1])
        count(groups, [(74, 75, 74.5/30)], (False, False, False))
        self.assertEqual(groups['single_different']['quiet'], 0)
        self.assertEqual(groups['single_different']['windows'], 1)

    def test_aggregate_publication(self):
        rows = read(TABLE)
        totals = validate(rows)
        self.assertEqual([totals[k] for k in ('different', 'equal_distance', 'earlier', 'later')],
                         [240, 23, 97, 143])
        self.assertEqual([int(rows[-1][k]) for k in ('windows', 'pairs', 'control', 'forward_gain',
                                                       'forward_loss', 'right_gain')], [200, 665, 6, 2, 1, 194])
        self.assertEqual(int(rows[-2]['forward_gain']), 918)

    def test_bad_rows(self):
        rows = read(TABLE)
        for key in ('control', 'forward_gain', 'forward_loss', 'right_gain', 'pairs', 'different',
                    'within_25ms', 'windows', 'earlier', 'later', 'quiet'):
            with self.assertRaises(ValueError):
                validate(rows[:-1]+[dict(rows[-1], **{key: int(rows[-1][key])+1})])
        with self.assertRaises(ValueError):
            validate(rows[::-1])


if __name__ == '__main__':
    unittest.main()
