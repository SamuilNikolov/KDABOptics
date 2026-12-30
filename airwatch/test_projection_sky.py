"""Audit camera availability, control eligibility and comparison denominators."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_sky import ARMS, PROFILES, SKIES, compare


def metrics(name):
    with (Path(__file__).resolve().parents[1]/'docs/metrics'/('projection_'+name+'.csv')).open() as f:
        return list(csv.DictReader(f))


class Sky(unittest.TestCase):
    def fixture(self):
        shape = (2, 2, 1, 3)
        mask = np.full(shape, 3, 'u1')
        codes = np.ones((2, len(ARMS), 2, 1, 3), 'u1')
        slots = np.full((2, 2, 1, 12), 80)
        return mask, codes, slots, np.full((2, 2), 'used', dtype='U10'), np.arange(2), np.arange(2)

    def test_partition(self):
        mask, code, slots, *rest = self.fixture()
        mask[0, 0, 0, 0] = 1
        code[0, :, 0, 0, 0] = 0
        mask[0, 0, 0, 1] = 6
        code[0, 0, 0, 0, 2] = 2
        code[0, 2, 0, 0, 2] = 2
        slots[0, 1, 0, 1] += 1
        slots[0, 1, 0, 6] += 1  # Ignored packet outside mask.
        code[1, 2] = 2
        code[1, 2, 1, 0, 2] = 1
        code[0, 2, 1, 0, 2] = 2
        actual = dict(((k, row['axis'], row['shift_m']), row)
                      for k, row in compare(mask, code, slots, *rest))
        row = actual[1, 'along', 25]
        self.assertEqual(row['gained'], 5)
        for group in ('unique', 'packets', 'eligibility', 'times', 'aligned'):
            self.assertEqual(row[group+'_gain'], 1)
        self.assertEqual(row['lost'], 1)
        self.assertEqual(row['aligned_loss'], 1)
        self.assertEqual(row['both_timed'], 2)
        self.assertEqual(row['all_usable'], 5)
        self.assertEqual(row['all_reports'], 4)
        self.assertEqual(row['all_quiet'], 3)
        self.assertEqual(row['all_timed_response'], 1)
        self.assertEqual(actual[0, 'along', 25]['partial'], 1)
        self.assertEqual(actual[1, 'control', 0]['eligibility_loss'], 0)

    def test_missing_prefix(self):
        mask, code, slots, status, groups, seeds = self.fixture()
        status[1, 0] = 'ambiguous'
        with self.assertRaises(ValueError):
            list(compare(mask, code, slots, status, groups, seeds))
        slots[1, 0] = -1
        mask[1, 0] = 0
        code[1, :, 0] = 0
        args = mask, code, slots, status, groups, seeds
        row = list(compare(*args))[1][1]
        self.assertEqual(row['support_loss'], 3)
        self.assertEqual(row['prefix_ambiguous'], 1)
        self.assertEqual(row['coverage_equal_pp'], -50.)
        code[1, 2, 0] = 1
        with self.assertRaises(ValueError):
            list(compare(*args))

    def test_public(self):
        rows = metrics('sky')
        def key(r):
            return r['profile'], r['axis'], int(r['shift_m'])
        geo = {(*key(r), r['level']): r for r in metrics('geometry') if r['factor'] == 'sky'}
        encounter = {key(r): r for r in metrics('encounter') if r['clock'] == 'shared'}
        cells = {(*key(r), r['sky']): r for r in rows}
        self.assertEqual(len(cells), len(rows))
        self.assertEqual(len(rows), len(PROFILES)*len(SKIES)*len(ARMS))
        for p in PROFILES:
            for a, m in ARMS:
                ref = encounter[p, a, m]
                part = [cells[p, a, m, sky] for sky in SKIES]
                for x, y in (('usable', 'blocks_usable'), ('warnings', 'blocks_warned'),
                             ('control', 'blocks_matched_control'), ('cleared', 'blocks_cleared'),
                             ('event', 'blocks_new' if m else 'blocks_warned'),
                             ('no_windows', 'unobserved'), ('partial', 'incomplete'), ('complete', 'complete'),
                             ('complete_warning', 'complete_warning'), ('complete_quiet', 'full_quiet_control'),
                             ('complete_event', 'full_new' if m else 'complete_warning')):
                    self.assertEqual(sum(int(r[x]) for r in part), int(ref[y]))
                for r in part:
                    def n(k):
                        return int(r[k])
                    self.assertEqual(r['clock'], 'shared')
                    self.assertEqual(n('scheduled'), 3168)
                    self.assertEqual(n('previous'), int(part[0]['event']))
                    self.assertEqual(n('event')-n('previous'), n('gained')-n('lost'))
                    self.assertEqual(n('usable')-int(part[0]['usable']), n('support_gain')-n('support_loss'))
                    self.assertEqual(n('both_current')-n('both_reference'),
                                     n('times_gain')+n('aligned_gain')-n('times_loss')-n('aligned_loss'))
                    self.assertLessEqual(n('all_quiet_times'), n('all_quiet'))
                    self.assertLessEqual(n('all_quiet'), n('all_reports'))
                    if m:
                        base = geo[p, a, m, r['sky']]
                        for x, y in (('control', 'false_warnings'), ('usable', 'usable'),
                                     ('event', 'gained'), ('warnings', 'warnings'), ('cleared', 'cleared')):
                            self.assertEqual(r[x], base[y])
