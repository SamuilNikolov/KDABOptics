from copy import deepcopy
from fractions import Fraction
import math
import unittest

from .projection_epoch_support import SUMMARY, decisions, groups, in_time, public_check, read_csv


class EpochSupportTests(unittest.TestCase):
    def test_closed_endpoints_and_midpoint(self):
        # With zero jitter, consecutive 30 Hz frames straddle the half-frame boundary.
        self.assertEqual(in_time(73, 3, 0.), (False, True))
        self.assertEqual(in_time(74, 3, 0.), (True, False))
        for error, result in [(-150, (False, True)), (-50, (True, True)), (50, (True, False))]:
            frame = 72 if error == -150 else 75
            epoch_jitter = Fraction(frame, 30) - Fraction(5, 2) - Fraction(error, 1000)
            self.assertEqual(in_time(frame, 3, epoch_jitter), result)
            for sign in (-1, 1):
                self.assertFalse(all(in_time(frame, 3, epoch_jitter+sign*Fraction(1, 10**12))))

    def test_direct_epoch_subtraction(self):
        for receipt in range(3, 15):
            for frame in range(30*receipt-22, 30*receipt-8):
                for j in range(-48, 49, 3):
                    epoch = receipt-Fraction(1, 2)+Fraction(j, 1000)
                    diff = Fraction(frame, 30)-epoch
                    expected = tuple(abs(diff+d) <= Fraction(1, 20) for d in (0, Fraction(1, 10)))
                    self.assertEqual(in_time(frame, receipt, Fraction(j, 1000)), expected)

    def test_only_contributing_pairs(self):
        self.assertEqual(list(groups(0, 0)), [('cell', 0, 0)])
        self.assertEqual(list(groups(1, 1)), [('cell', 1, 1)])
        for n in range(2, 5):
            for k in range(n+1):
                labels = [g for g, _, _ in groups(n, k)]
                self.assertIn('usable', labels)
                self.assertIn('every' if k == n else 'none' if not k else 'partial', labels)
                self.assertEqual('at_least_two' in labels, k >= 2)
        with self.assertRaises(ValueError):
            list(groups(3, 4))

    def test_decisions_ignore_epoch_flags(self):
        self.assertEqual(decisions([([1], [math.nan, math.nan])]*3, 0)[1]['usable'], 0)
        data = [([9], [0., 4.9]), ([9], [3., 4.]), ([9], [6., 0.])]
        mask, a = decisions(data, 0)
        self.assertEqual((mask, a['quiet'], a['new_forward'], a['new_right']), (9, 1, 1, 1))
        data[0] = ([9], [9., 0.])
        self.assertEqual(decisions(data, 0)[1]['new_forward'], 0)
        data[0] = ([3], [9., 0.])
        with self.assertRaises(ValueError):
            decisions(data, 0)
        with self.assertRaises(ValueError):
            decisions([([1], [0., 1.])]*3, 0)

    def test_public_reconciliation(self):
        data = read_csv(SUMMARY)
        public_check(data)
        for group, field in [('every', 'windows'), ('none', 'control'), ('partial', 'within'),
                             ('at_least_two', 'new_forward'), ('usable', 'reports'), ('cell', 'passages')]:
            changed = deepcopy(data)
            row = next(r for r in changed if r['group'] == group)
            row[field] = '99'
            with self.assertRaises(ValueError):
                public_check(changed)
        with self.assertRaises(ValueError):
            public_check(data + [dict(data[0], clock='other')])

    def test_published_breakdown(self):
        body = (SUMMARY.parents[1]/'PROJECTION_EPOCH_SUPPORT.md').read_text(encoding='utf8')
        data = read_csv(SUMMARY)
        cells = [x for x in data if x['group'] == 'cell' and x['clock'] == 'shared']
        for n, label in [(2, 'two'), (3, 'three'), (4, 'four')]:
            rows = [r for r in cells if int(r['pairs']) == n]
            count = sum(int(r['windows']) for r in rows)
            every, = [int(r['windows']) for r in rows if int(r['marked']) == n]
            self.assertIn(f'{every:,} of {count:,} {label}-pair windows', body)
        for r in data:
            if r['group'] in ('every', 'partial', 'none'):
                title = 'Nominal' if r['clock'] == 'shared' else 'Extra 100 ms'
                part = {'every': 'All', 'partial': 'Some', 'none': 'None'}[r['group']]
                values = [f'{int(r[k]):,}' for k in ('windows', 'control', 'quiet', 'new_forward', 'new_right')]
                self.assertIn('| '+' | '.join([title, part, *values])+' |', body)
