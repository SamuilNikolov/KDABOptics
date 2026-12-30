"""Directional endpoints and matched controls on frozen image residuals."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_axes import MISSING, RULES, count, flags


class Axes(unittest.TestCase):
    def test_components_and_threshold_equality(self):
        x = np.array([[0., 0.], [3., 4.], [-5., 1.], [1., 5.], [5., -5.], [np.nan, np.nan]])
        mask = np.array([3, 5, 6, 9, 15, 8], 'u1')
        np.testing.assert_array_equal(flags(x, mask), [0, 1, 3, 5, 7, MISSING])
        mask[-1] = 3
        with self.assertRaises(ValueError):
            flags(x, mask)

    def test_new_warning_from_a_quiet_control(self):
        c = np.array([[5, 0, 0], [0, 3, 0]], 'u1')
        new = np.array([[3, 1, 5], [3, 0, 3]], 'u1')
        mask = np.full(new.shape, 3, 'u1')
        changed = mask.copy()
        changed[-1, -1] = 5
        full, x, y = count(new, changed, c, mask, True, np.arange(2), np.arange(2))
        self.assertEqual(full['matched'], 5)
        self.assertEqual(full['response'], 3)
        self.assertEqual(x['response'], 2)
        self.assertEqual(x['gained'], 1)
        self.assertEqual(x['lost'], 2)
        self.assertEqual(x['common_quiet'], 3)
        self.assertEqual(x['common_raw'], 1)
        self.assertEqual(x['cleared'], 1)
        self.assertEqual(y['response'], 1)
        self.assertEqual(y['gained'], 0)

    def test_missing_and_empty_common_set(self):
        x = np.full((2, 1), MISSING, 'u1')
        mask = np.zeros_like(x)
        for row in count(x, mask, x, mask, True, np.arange(2), np.arange(2)):
            self.assertEqual(row['response'], 0)
            self.assertIsNone(row['usable_pct'])
            self.assertIsNone(row['common_difference_pp'])
        with self.assertRaises(ValueError):
            list(count(x, mask+3, x, mask, True, np.arange(2), np.arange(2)))

    def test_public_data(self):
        root = Path(__file__).resolve().parents[1]/'docs/metrics'

        def read(name):
            with (root/(name+'.csv')).open(encoding='utf8') as f:
                return list(csv.DictReader(f))

        def key(r):
            return r['profile'], r['clock'], r['axis'], r['shift_m']

        old = {key(r): r for r in read('report_projection')}
        anchors = {key(r): r for r in read('projection_anchors') if r['subset'] == 'all'}
        terms = {(r['profile'], r['clock']): r for r in read('projection_terms') if r['subset'] == 'report'}
        rows = read('projection_axes')
        data = {(key(r), r['point'], r['rule']): r for r in rows}
        self.assertEqual(len(data), len(rows))
        self.assertEqual(len(rows), 264)
        for (k, point, rule), r in data.items():
            n = data[k, point, 'norm']
            target = int(n['raw'])
            self.assertEqual(sum(int(r[x]) for x in ('norm_only', 'horizontal_only', 'vertical_only',
                                                     'both_axes')), target)
            if rule != 'norm':
                self.assertEqual(int(r['raw']), int(n[rule+'_only'])+int(n['both_axes']))
            self.assertEqual(int(r['retained'])+int(r['gained']), int(r['response']))
            self.assertEqual(int(r['retained'])+int(r['lost']), int(n['response']))
            self.assertEqual(r['matched'], n['matched'])
            self.assertEqual(r['usable'], old[k]['usable'])
            if point == 'report':
                self.assertEqual(n['raw'], terms[k[:2]]['warnings'])
            else:
                self.assertEqual(n['raw'], anchors[k][point])
                if k[-1] != '0':
                    self.assertEqual(n['response'], anchors[k][point+'_new'])
            if point == 'measured':
                self.assertEqual(n['raw'], old[k]['warnings'])
                self.assertEqual(n['cleared'], old[k]['lost_alerts'])
                self.assertEqual(n['matched'], old[k]['matched'])
            if k[-1] == '0':
                self.assertEqual(r['response'], r['raw'])
                self.assertEqual(r['gained'], '0')
            else:
                self.assertEqual(r['common_quiet'], n['quiet'])
                self.assertEqual(r['common_raw'], r['retained'])
                self.assertEqual(int(r['matched_raw'])-int(r['matched_control']),
                                 int(r['response'])-int(r['cleared']))
