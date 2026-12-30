"""Paired attribution must hold the original warning selection fixed."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_display_reference import summarize


class Reference(unittest.TestCase):
    def setUp(self):
        self.mask = np.array([[[3, 5, 6]], [[15, 15, 0]]], 'u1')
        self.far = np.array([[[True, False, True]], [[False, False, False]]])
        self.observed = np.array([[[2, 1, 2]], [[2, 2, 0]]], 'u1')
        self.exact = np.array([[[1, 2, 2]], [[1, 2, 0]]], 'u1')
        self.x = np.array([[[25., -1., -30.]], [[8., np.nan, np.nan]]])
        self.y = np.array([[[-4., -25., -28.]], [[3., 1., np.nan]]])

    def rows(self, arm=('control', 0), base=None):
        data = (self.mask, self.far, self.observed, self.exact, self.x, self.y)
        if base is None:
            base = self.mask, self.observed, self.exact
        return {r['subset']: r for r in summarize('guarded', 'shared', arm, [1, 2], data, base)}

    def test_fixed_selection(self):
        data = self.rows()
        r = data['warned']
        self.assertEqual((r['selected'], r['paired'], r['missing_pct']), (4, 3, 25.))
        self.assertEqual((r['measured'], r['reference'], r['both']), (4, 2, 2))
        self.assertEqual((r['large_removed'], r['large_retained'], r['large_added']), (1, 1, 0))
        self.assertEqual(data['reference_warned']['large_added'], 1)
        self.assertEqual(r['measured_median_abs_m'], 25.)
        self.assertEqual(r['reference_median_abs_m'], 4.)
        self.assertEqual(r['equal_delta_mae_m'], -8.25)
        self.assertEqual((r['omit_min_m'], r['omit_max_m']), (-11.5, -5.))
        self.assertIsNone(r['wrong_measured'])
        self.assertEqual(data['flagged_large']['paired'], 2)
        self.assertEqual(data['flagged_large']['reference'], 1)
        self.assertEqual(data['near_large']['selected'], 0)
        self.assertIsNone(data['near_large']['missing_pct'])

    def test_distinct_controls(self):
        base = self.mask.copy()
        base[1, 0, 0] = 7
        a = np.array([[[1, 1, 2]], [[1, 1, 0]]], 'u1')
        b = np.array([[[1, 1, 1]], [[1, 2, 0]]], 'u1')
        data = self.rows(('right', -25), (base, a, b))
        r = data['new']
        self.assertEqual((r['selected'], r['paired'], r['new_both']), (2, 1, 0))
        self.assertEqual((r['wrong_measured'], r['wrong_reference'], r['flips']), (1, 0, 1))
        self.assertEqual(r['reference_signed_error_m'], 21.)
        self.assertEqual(data['reference_new']['selected'], 2)

    def test_published_pairs(self):
        def read(name):
            path = Path(__file__).resolve().parents[1]/'docs/metrics'/('projection_'+name+'.csv')
            with path.open(encoding='utf8') as f:
                keys = ('profile', 'clock', 'axis', 'shift_m', 'subset')
                data = list(csv.DictReader(f))
            table = {tuple(r[k] for k in keys): r for r in data}
            self.assertEqual(len(table), len(data))
            return table

        result, anchors, display = map(read, ['display_reference', 'anchors', 'display'])
        self.assertEqual(len(result), 256)
        for key, row in result.items():
            parent = anchors[key[:-1]+('all',)]
            self.assertEqual(parent['usable'], row['usable'])
            self.assertEqual(row['missing'], '0')
            self.assertEqual(row['paired'], row['selected'])
            for col in ('measured', 'reference', 'flagged', 'both', 'measured_new', 'reference_new', 'new_both'):
                self.assertLessEqual(int(row[col]), int(row['selected']))
            if key[-1] == 'all':
                for col in ('measured', 'reference', 'both', 'measured_new', 'reference_new', 'new_both'):
                    self.assertEqual(row[col], parent[col])
                self.assertEqual(row['flagged'], parent['concern'])
            if key[-1] in ('all', 'warned', 'new'):
                prior = display[key]
                self.assertEqual(row['selected'], prior['selected'])
                self.assertEqual(row['measured_p90_abs_m'], prior['p90_abs_m'])
                self.assertEqual(row['measured_median_abs_m'], prior['median_abs_m'])
                self.assertEqual(row['measured_mae_m'], prior['mae_m'])
                self.assertEqual(row['wrong_measured'], prior['wrong_sign'])
                self.assertEqual(int(row['large_retained'])+int(row['large_removed']), int(prior['at_least_25']))
            if key[-1] == 'reference_warned':
                self.assertEqual(row['selected'], parent['reference'])
                self.assertEqual(row['measured'], parent['both'])
            if key[-1] == 'reference_new':
                self.assertEqual(row['selected'], parent['reference_new'])
                self.assertEqual(row['measured_new'], parent['new_both'])
            if key[-1] == 'all' and key[2] == 'control':
                for group in ('near', 'flagged'):
                    small, large = (result[key[:-1]+(group+'_'+q,)] for q in ('small', 'large'))
                    for col in ('selected', 'measured', 'reference', 'both'):
                        self.assertEqual(int(small[col])+int(large[col]),
                                         int(anchors[key[:-1]+(group,)]['usable' if col == 'selected' else col]))
            if int(row['selected']):
                self.assertAlmostEqual(float(row['reference_mae_m'])-float(row['measured_mae_m']),
                                       float(row['delta_mae_m']), places=5)
        r = result['guarded', 'shared', 'control', '0', 'large_warned']
        self.assertEqual(tuple(r[k] for k in ('paired', 'flagged', 'reference', 'large_removed')),
                         ('188', '188', '0', '188'))

    def test_incompatible(self):
        self.mask[0, 0, 0] = 1
        with self.assertRaises(ValueError):
            self.rows()
        self.mask[0, 0, 0] = 3
        self.x[1, 0, 2] = 0.
        with self.assertRaises(ValueError):
            self.rows()
