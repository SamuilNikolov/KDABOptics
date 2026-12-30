import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_interpolate_error import EPS, stats, summarize, vectors


class LocalizationTest(unittest.TestCase):
    def test_interpolation_at_wrong_epoch(self):
        # Earlier, later, half-way. Actual measurement coincides with the earlier point.
        p = np.array([[[0., 0.]], [[8., 0.]], [[4., 0.]]])
        truth = np.array([[[4., 0.]], [[0., 0.]]])
        err = vectors(truth, p, 2000.)
        np.testing.assert_array_equal(err[..., 0, 0], [[2., -2., 0.], [0., -4., -2.]])
        np.testing.assert_array_equal(err[..., 0, 1], 0.)

    def test_partial_missing_and_bad_focal(self):
        p = np.zeros((3, 5, 2))
        ref = p[:2].copy()
        p[0, 0, 1] = np.nan
        with self.assertRaises(ValueError):
            vectors(ref, p, 1.)
        p[0, 0, :] = np.nan
        self.assertTrue(np.isnan(vectors(ref, p, 1.)[:, 0, 0]).all())
        for f in (0., -1., np.nan, np.inf):
            with self.assertRaises(ValueError):
                vectors(ref, p, f)

    def test_equal_weight_and_missing_passage(self):
        data = np.array([[10., 10.], [10., np.nan], [1., np.nan], [np.nan, np.nan]])
        result = stats(data, np.full_like(data, 7.), np.isfinite(data), np.array([0, 0, 1, 2]))
        self.assertEqual((result['passages'], result['n']), (2, 4))
        self.assertEqual(result['change'], .75)
        self.assertEqual(result['equal_change'], -1.5)
        self.assertEqual((result['omit_low'], result['omit_high']), (-6., 3.))
        self.assertEqual((result['improved'], result['worse']), (1, 3))

    def test_ties_and_single_passage(self):
        x = EPS*np.array([0., 1.5, 2., 2.5, 4.])
        result = stats(x, np.full_like(x, 2*EPS), np.ones_like(x, bool), np.zeros(5))
        self.assertEqual((result['improved'], result['worse'], result['tied']), (1, 1, 3))
        self.assertIsNone(result['omit_low'])
        self.assertIsNone(result['omit_high'])
        with self.assertRaises(ValueError):
            stats(x, x, np.zeros_like(x, bool), np.zeros(5))

    def test_partition_and_no_imputation(self):
        kind = np.zeros((1, 96, 12), dtype='u1')
        kind[0, 0, :7] = np.arange(7)
        err = np.full((1, 2, 3, 96, 12, 2), np.nan)
        err[:, :, :2, 0, 3:7] = 0.
        err[:, :, 2, 0, 4:7] = 0.
        err[0, 0, 0, 0, 5, 0] = 2.
        inside = np.ones((1, 2, 96, 12), bool)
        inside[0, 1, 0, 5] = False
        groups = np.array([0])
        rows = list(summarize('shared', err, kind, inside, groups))
        self.assertEqual(len(rows), 30)
        for row in rows:
            self.assertEqual((row['strict'], row['fallback_only']), (3, 1))
            self.assertEqual(row['n'], {'supported': 3, 'interpolated': 2}.get(row['subset'], 1))
            changed = row['subset'] in ('midpoint', 'interpolated', 'supported')
            self.assertEqual(row['outside'], int(changed and row['epoch'] == 'measurement'))
            self.assertEqual(row['improved'], int(changed and row['epoch'] == 'query'
                                                  and row['rule'] != 'earlier'))
        err[0, 0, 2, 0, 3] = 0.
        with self.assertRaises(ValueError):
            list(summarize('shared', err, kind, inside, groups))

    def test_published_results(self):
        def read(name):
            file = Path(__file__).resolve().parents[1]/f'docs/metrics/projection_{name}.csv'
            with file.open() as source:
                return list(csv.DictReader(source))
        parent = {r['clock']: r for r in read('interpolate')}
        table = read('interpolate_error')
        data = {(r['clock'], r['epoch'], r['subset'], r['rule']): r for r in table}
        self.assertEqual(len(table), 60)
        self.assertEqual(len(data), 60)
        for (clock, epoch, subset, rule), row in data.items():
            prior = parent[clock]
            self.assertEqual(row['scheduled'], prior['slots'])
            self.assertEqual(row['fallback_only'], prior['fallback'])
            n = {s: int(prior[s]) for s in ('exact', 'midpoint', 'other')}
            n['interpolated'] = n['midpoint']+n['other']
            n['supported'] = n['exact']+n['interpolated']
            self.assertEqual(int(row['strict']), n['supported'])
            self.assertEqual(int(row['n']), n[subset])
            self.assertEqual(sum(int(row[k]) for k in ('improved', 'worse', 'tied')), n[subset])
            self.assertEqual((row['outside'], row['passages']), ('0', '9'))
            if epoch == 'query':
                self.assertEqual(row, dict(data['shared', epoch, subset, rule], clock=clock))
            if rule == 'earlier' or subset == 'exact' or (rule == 'later' and subset == 'other'):
                self.assertEqual(row['tied'], row['n'])
            baseline = data[clock, epoch, subset, 'earlier']
            self.assertAlmostEqual(float(row['change']), float(row['mean'])-float(baseline['mean']))
            self.assertLessEqual(float(row['omit_low']), float(row['equal_change'])+1.e-12)
            self.assertGreaterEqual(float(row['omit_high']), float(row['equal_change'])-1.e-12)
            if subset in ('supported', 'interpolated'):
                parts = ('midpoint', 'other') if subset == 'interpolated' else ('exact', 'interpolated')
                total = sum(n[s]*float(data[clock, epoch, s, rule]['mean']) for s in parts)
                self.assertAlmostEqual(total/n[subset], float(row['mean']))
