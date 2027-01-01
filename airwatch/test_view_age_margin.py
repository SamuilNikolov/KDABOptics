"""Threshold boundary, path coverage and reconstruction checks for the analytical views."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .view_age_margin import calculate, describe, margins
from .view_geometry import check


ROOT = Path(__file__).resolve().parents[1]/'docs/metrics'


class AgeMargin(unittest.TestCase):
    def test_exact_bound_and_direction(self):
        a = np.array([[5., 0.], [6., 0.], [4., 0.], [3., 0.], [6., 0.], [5., 0.], [4., 0.]])
        b = np.array([[5., 0.], [5., 0.], [3., 4.], [3., 1.], [0., 6.], [4., 0.], [5., 0.]])
        _, _, f = margins(a, b)
        expected = {'stable_warning': [0, 1], 'stable_quiet': [3], 'possible': [2, 4, 5, 6],
                    'possible_unchanged': [4], 'gained': [2, 6], 'lost': [5], 'changed': [2, 5, 6]}
        for key, positions in expected.items():
            np.testing.assert_array_equal(np.flatnonzero(f[key]), positions)
        with self.assertRaises(ValueError):
            margins(a, b[:-1])
        a[0, 0] = np.nan
        with self.assertRaises(ValueError):
            margins(a, b)

    def test_empty_and_grouped(self):
        a = np.full((2, 3, 2), 4.)
        b = np.zeros_like(a)
        keep = np.zeros((2, 3), bool)
        r, _ = describe(a, b, keep)
        self.assertIsNone(r['start_min'])
        self.assertEqual((r['scheduled'], r['eligible'], r['paths']), (6, 0, 0))
        keep[0] = True
        r, changed = describe(a, b, keep)
        self.assertEqual((r['changed'], r['changed_paths']), (3, 1))
        np.testing.assert_array_equal(changed, keep)

    def test_against_lateral_counts(self):
        tables = calculate()
        check(ROOT, tables)
        with (ROOT/'view_lateral_age.csv').open() as f:
            ref = {(x['site'], x['displacement']): x for x in csv.DictReader(f) if x['group'] == 'all'}
        rows = tables['view_age_margin.csv']
        self.assertEqual(len(rows), 12)
        grouped = {(x['speed_mps'], x['site'], x['displacement']): x for x in rows}
        for r in rows:
            self.assertEqual(r['eligible'], r['stable_warning']+r['stable_quiet']+r['possible'])
            self.assertEqual(r['possible'], r['possible_unchanged']+r['changed'])
            self.assertEqual(r['changed'], r['gained']+r['lost'])
            self.assertLessEqual(r['changed_paths'], r['possible_paths'])
            self.assertLessEqual(r['possible_paths'], r['paths'])
            if r['speed_mps'] != 'all':
                continue
            k = r['site'], r['displacement']
            for name in ('eligible', 'scheduled', 'paths', 'gained', 'lost'):
                self.assertEqual(r[name], int(ref[k][name]))
            for name in ('eligible', 'scheduled', 'paths', 'gained', 'lost', 'possible',
                         'possible_paths', 'changed_paths', 'paths_unchanged_both', 'stable_warning'):
                self.assertEqual(r[name], sum(grouped[g, *k][name] for g in ('32-44', '72-77')))
            self.assertLessEqual(r['stable_warning'], int(ref[k]['persistent']))
            self.assertLessEqual(r['stable_quiet'], int(ref[k]['absent']))
        for site in ('near', 'oblique'):
            a, b = [grouped['all', site, k] for k in ('opposed', 'reinforced')]
            self.assertEqual(a['paths_unchanged_both'], b['paths_unchanged_both'])
            self.assertLessEqual(max(a['changed_paths'], b['changed_paths']), a['paths']-a['paths_unchanged_both'])


if __name__ == '__main__':
    unittest.main()
