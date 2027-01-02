"""Public consistency checks on paired 1 Hz warnings under calibration omissions."""
from itertools import product
import unittest

from .projection_omit_windows import TABLE, membership, read, summarize


class OmissionWindowTests(unittest.TestCase):
    def setUp(self):
        self.rows = read(TABLE)

    def test_ordered_membership(self):
        for a, b in product(product((-1, 23, 24), repeat=4), repeat=2):
            x = {j for j, k in enumerate(a) if k >= 0}
            y = {j for j, k in enumerate(b) if k >= 0}
            if min(len(x), len(y)) < 2:
                expected = 'neither' if max(len(x), len(y)) < 2 else 'lost' if len(x) >= 2 else 'recovered'
            elif x != y:
                expected = 'different_reports'
            else:
                expected = 'identical' if a == b else 'different_frames'
            self.assertEqual(membership(a, b), expected)

    def test_all_scheduled_and_matched(self):
        results = summarize(self.rows)
        totals, matched = results['total'], results['matched']
        self.assertEqual([totals[k] for k in ('windows', 'base_usable', 'new_usable',
                         'base_control', 'new_control', 'base_forward_gain', 'new_forward_gain',
                         'base_right_gain', 'new_right_gain')], [63360, 44408, 42431, 3024, 2873,
                                                               3680, 3532, 41384, 39558])
        self.assertEqual([matched[k] for k in ('windows', 'base_control', 'new_control', 'both_quiet',
                          'paired_forward', 'revised_forward', 'appeared_forward', 'cleared_forward')],
                         [41917, 2773, 2791, 39082, 3470, 3496, 234, 208])
        self.assertEqual(matched['paired_right'], matched['both_quiet'])
        self.assertEqual(matched['revised_right'], matched['both_quiet'])

    def test_coverage_and_accounting(self):
        r = summarize(self.rows)
        self.assertEqual(r['missing']['windows'], 2700)
        self.assertEqual(r['missing']['base_usable'], 1953)
        self.assertEqual(r['lost']['windows']-r['missing']['base_usable'], 48)
        self.assertEqual(r['recovered']['windows'], 24)
        self.assertEqual(r['different_reports']['windows'], 490)
        self.assertEqual(r['matched']['windows'], 28506 + 13411)
        def delta(name):
            return r[name]['new_forward_gain']-r[name]['base_forward_gain']
        self.assertEqual([delta(k) for k in ('lost', 'recovered', 'different_reports', 'different_frames',
                                            'identical')], [-168, 4, -8, 24, 0])
        self.assertEqual(delta('missing'), -168)
        self.assertEqual(delta('shorter'), -194)
        self.assertEqual(delta('longer'), 214)
        self.assertEqual(delta('total'), -148)

    def test_corrupted_cells(self):
        for rows in (self.rows[1:], self.rows+self.rows[:1]):
            with self.assertRaises(ValueError):
                summarize(rows)
        i = next(i for i, r in enumerate(self.rows) if r['original'] != r['omitted']
                 and r['support'] == 'different_frames')
        row = self.rows[i]
        for patch in (dict(correction='missing'), dict(support='lost'), dict(support='identical'),
                      dict(windows=int(row['windows'])-1), dict(extra=1), dict(omitted='Q-W'),
                      dict(correction='unchanged'), dict(windows=0)):
            with self.assertRaises(ValueError):
                summarize(self.rows[:i]+[dict(row, **patch)]+self.rows[i+1:])


if __name__ == '__main__':
    unittest.main()
