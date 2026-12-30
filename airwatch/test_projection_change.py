"""Paired first warning comparisons with a fixed opening window."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_change import ARMS, compare, means, paired


class Pinhole:
    model = 1
    f = 1000.

    @staticmethod
    def project(reports):
        return reports[..., :2], reports[..., 2] > 0


class Change(unittest.TestCase):
    def test_signed_means_and_freshness(self):
        reports = np.zeros((2, 1, 12, 3))
        reports[..., 0] = np.arange(12)
        reports[..., 2] = 1
        reports[1, 0, 5, 2] = -1
        reasons = np.zeros((1, 12), dtype='u1')
        reasons[0, 3:5] = 1
        points = np.zeros((1, 12, 2))
        points[reasons != 0] = np.nan
        x, mask, outside = means(Pinhole(), reports, points, reasons)
        self.assertEqual(mask[0, 0, 0], 7)
        self.assertEqual(mask[0, 0, 1], 3)
        self.assertTrue(outside[1, 0, 5])
        np.testing.assert_array_equal(x[0, 0, 0], [1., 0.])
        self.assertTrue(np.isnan(x[0, 0, 1]).all())
        self.assertTrue(np.isnan(x[1, 0, 2]).all())
        self.assertEqual(x[0, 0, 2, 0], 3.5)
        r = compare(x, mask)
        self.assertEqual(r['scores'][1, 0, 0, 2], 2.5)

    def test_change_boundary_and_translation(self):
        x = np.zeros((2, 1, 9, 2))
        x[..., 0] = -2.
        x[1, :, 3:, 0] = 3.
        mask = np.full(x.shape[:-1], 15, 'u1')
        r = compare(x, mask)
        self.assertEqual(r['first'][0, 1, 0], 0)
        self.assertEqual(r['first'][1, 1, 0], 3)
        self.assertEqual(r['status'][1, 1, 0], 6)
        for offset in [[.6, -.8], [-7., 2.]]:
            y = compare(x+offset, mask)
            np.testing.assert_allclose(r['scores'][1, ..., 1:], y['scores'][1, ..., 1:])
        self.assertTrue(np.all(y['status'] == 1))

    def test_no_search_for_later_baseline(self):
        x = np.zeros((2, 3, 9, 2))
        mask = np.full(x.shape[:-1], 15, 'u1')
        x[:, 0, 0] = np.nan
        mask[:, 0, 0] = 1
        x[:, 1, 0, 1] = 5.
        x[:, 2, 1:] = np.nan
        mask[:, 2, 1:] = 7
        r = compare(x, mask)
        np.testing.assert_array_equal(r['status'], np.tile([0, 1, 2], (2, 2, 1)))
        self.assertFalse(r['first'].any())
        self.assertTrue(np.isnan(r['scores'][1, :, 0]).all())
        x[1, 1, 0, 1] *= -1
        with self.assertRaises(ValueError):
            compare(x, mask)

    def test_both_rules_use_their_own_controls(self):
        x = np.zeros((2, 1, 9, 2))
        x[..., 0] = 4.
        x[0, 0, 1:, 0] = 6.
        x[1, 0, 2:, 0] = 10.
        mask = np.full(x.shape[:-1], 15, 'u1')
        r = compare(x, mask)
        self.assertEqual(r['status'][0, 1, 0], 4)
        self.assertEqual(r['status'][1, 1, 0], 6)
        mask[1, 0, 2] = 11
        self.assertEqual(compare(x, mask)['status'][1, 1, 0], 5)

    def test_omissions_and_denominators(self):
        state = np.array([[6, 6, 3, 0], [3, 6, 6, 0]])
        first = np.where(state == 6, 4, 0)
        g, s = np.array([1, 1, 2, 3]), np.array([0, 0, 0, 1])
        r = paired(state, first, True, 4, g, s)
        self.assertEqual((r['fixed'], r['change'], r['both'], r['quiet']), (2, 2, 1, 3))
        self.assertEqual(r['equal_pp'], 16.666667)
        self.assertEqual(r['omit_seed_low_pp'], 0)
        self.assertEqual(r['omit_seed_high_pp'], 25)
        zero = np.zeros_like(state)
        self.assertIsNone(paired(zero, zero, False, 8, g, s)['quiet_difference_pp'])
        with self.assertRaises(ValueError):
            paired(state, first, True, 4, g, np.array([0, 1, 0, 1]))

    def test_published_pairs(self):
        root = Path(__file__).resolve().parents[1]/'docs/metrics'

        def key(r):
            return r['profile'], r['clock'], r['shape'], r['axis'], int(r['shift_m'])

        with (root/'projection_onset.csv').open(encoding='utf8') as f:
            earlier = {key(r): r for r in csv.DictReader(f) if r['rule'] == 'fixed' and key(r)[2:] in ARMS}
        with (root/'projection_change.csv').open(encoding='utf8') as f:
            rows = list(csv.DictReader(f))
        data = {(key(r), int(r['horizon_s'])): r for r in rows}
        self.assertEqual(len(data), len(rows))
        self.assertEqual(len(rows), len(earlier)*2)
        self.assertEqual(len(earlier), 72)
        for k, old in earlier.items():
            for h in (4, 8):
                r = data[k, h]
                for name in list(old)[6:]:
                    self.assertEqual(r['fixed_'+name], old[name])
                event = 'incremental' if k[-1] else 'warned'
                for label in ('fixed', 'change'):
                    self.assertEqual(r[label], r[f'{label}_{event}_{h}s'])
                    self.assertEqual(r[label+'_quiet'], r['quiet'])
                self.assertEqual(int(r['fixed']), int(r['both'])+int(r['lost']))
                self.assertEqual(int(r['change']), int(r['both'])+int(r['gained']))
                self.assertEqual(sum(int(r[x]) for x in ('more', 'tied', 'fewer')), 9)
                self.assertAlmostEqual(float(r['difference_pp']),
                                       100.*(int(r['gained'])-int(r['lost']))/5280, places=5)
