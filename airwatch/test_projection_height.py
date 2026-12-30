"""Vertical shifts, quiet baselines at the correct height, and missing observations."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_height import ARMS, HEIGHTS, MISSING, NAMES, decide, raise_reports, summarize


class Height(unittest.TestCase):
    def test_raise(self):
        x = np.arange(5*2*12*3.).reshape(5, 2, 12, 3)
        original = x.copy()
        raised = raise_reports(x).reshape(len(HEIGHTS), *x.shape)
        np.testing.assert_array_equal(original, x)
        for z, block in zip(HEIGHTS, raised, strict=True):
            np.testing.assert_array_equal(block-x, np.broadcast_to([0., 0., z], x.shape))
        x[0, 0, 0, 2] = np.nan
        with self.assertRaises(ValueError):
            raise_reports(x)

    def test_direction_equality_and_missingness(self):
        mask = np.full((len(HEIGHTS), len(ARMS), 2), 3, 'u1')
        d = np.zeros((*mask.shape, 2))
        d[0, 1, 0] = (-3., 4.)
        mask[0, 1, 1] = 4
        cuts = np.array([6., 3., 4.])
        with self.assertRaises(ValueError):
            decide(d, mask, cuts)
        d[0, 1, 1] = np.nan
        calls = decide(d, mask, cuts)
        self.assertEqual(list(calls[:, 0, 1, 0]), [1, 0, 1, 1])
        self.assertTrue(np.all(calls[:, 0, 1, 1] == MISSING))

    def test_four_causes_of_loss(self):
        mask = np.full((len(HEIGHTS), len(ARMS), 4), 3, 'u1')
        mask[1, 1, 0] = 7
        mask[1, :, 2] = 6
        calls = np.zeros((len(NAMES), *mask.shape), 'u1')
        calls[:, 0, 1] = 1
        calls[:, 1, 0, 1] = 1
        calls[:, 2, 0] = 1
        line = [(mask, calls)]*2
        g = np.arange(2)
        data = {(r['up_m'], r['axis'], r['shift_m'], r['rule']): r
                for r in summarize('test', 'shared', line, g, g)}
        a = data[-10, *ARMS[1], 'norm']
        self.assertEqual(a['lost'], 8)
        self.assertEqual(a['new'], 0)
        for key in ('support', 'prior_warning', 'different_mask', 'quiet'):
            self.assertEqual(a['lost_'+key], 2)
        b = data[10, *ARMS[1], 'norm']
        self.assertEqual(b['baseline_raw'], 8)
        self.assertEqual(b['common_quiet'], 0)
        self.assertIsNone(b['common_pp'])
        self.assertEqual(data[10, *ARMS[0], 'norm']['new'], 8)

    def test_public_reconciliation(self):
        root = Path(__file__).resolve().parents[1]/'docs/metrics'

        def read(name):
            with (root/(name+'.csv')).open(encoding='utf8') as f:
                return list(csv.DictReader(f))

        def key(r):
            return r['profile'], r['clock'], r['axis'], int(r['shift_m']), r['rule']

        prior = {key(r): r for r in read('projection_axis_cutoff') if r['percentile'] == '95'}
        for row in read('projection_axes'):
            if row['point'] == 'measured' and row['rule'] == 'norm':
                prior[(*key(row)[:-1], 'fixed')] = row
        rows = read('projection_height')
        data = {(*key(r), int(r['up_m'])): r for r in rows}
        self.assertEqual(len(data), len(rows))
        self.assertEqual(len(rows), 400)
        for (p, t, a, m, rule, z), r in data.items():
            self.assertIn(z, HEIGHTS)
            self.assertIn((a, m), ARMS)
            self.assertIn(rule, NAMES)
            earlier = prior[p, t, a, m, rule]
            if not z:
                self.assertEqual(tuple(r[k] for k in ('raw', 'usable', 'matched', 'cleared')),
                                 tuple(earlier[k] for k in ('raw', 'usable', 'matched', 'cleared')))
                self.assertEqual(int(r['new']), int(earlier['response']) if m else 0)
            base = data[p, t, 'control', 0, rule, z if m else 0]
            ref = data[p, t, a, m, rule, 0] if m else data[p, t, a, m, 'norm', z]
            self.assertEqual((r['baseline_raw'], r['baseline']), (base['raw'], base['usable']))
            self.assertEqual(r['reference_new'], ref['new'])
            self.assertEqual(int(r['new'])-int(ref['new']), int(r['gained'])-int(r['lost']))
            self.assertEqual(int(r['lost']), sum(int(r['lost_'+k]) for k in
                             ('support', 'prior_warning', 'different_mask', 'quiet')))
            self.assertEqual(int(r['matched_raw'])-int(r['matched_base']), int(r['new'])-int(r['cleared']))
            for col, diff in [('usable', 'support_gained'), ('baseline', 'support_lost')]:
                self.assertEqual(int(r[col]), int(r[diff])+int(r['matched'])+int(r['changed']))
            self.assertEqual(int(r['common_quiet']) == 0, not r['common_pp'])
            if r['common_pp']:
                self.assertAlmostEqual(float(r['common_pp']), 100.*(int(r['common_new'])-int(r['common_ref']))
                                       / int(r['common_quiet']), places=5)
