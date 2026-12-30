"""Selection on an image warning changes which signed estimates would be shown."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_display import summarize


class Display(unittest.TestCase):
    def test_paired_selection(self):
        mask = np.array([[[3, 3, 3]], [[0, 15, 15]]], 'u1')
        code = np.array([[[2, 1, 2]], [[0, 2, 2]]], 'u1')
        x = np.array([[[25., 0., -25.]], [[np.nan, np.nan, 24.]]])
        old = mask.copy()
        old[0, 0, 2] = 5
        before = np.array([[[1, 1, 1]], [[0, 1, 2]]], 'u1')
        new, data = summarize('guarded', 'shared', ('right', 25), [1, 2], (mask, code, x), (old, before))
        t = {r['subset']: r for r in data}
        self.assertEqual(new.sum(), 2)
        self.assertEqual((t['new']['estimates'], t['new']['missing']), (1, 1))
        self.assertEqual(t['warned']['wrong_sign'], 1)
        self.assertEqual(t['warned']['at_least_25'], 2)
        self.assertEqual(t['quiet']['zero_sign'], 1)
        self.assertEqual(t['warned']['mae_m'], 17.)
        self.assertEqual(t['warned']['equal_passage_mae_m'], 13.)
        self.assertEqual(t['all']['unavailable'], 1)
        self.assertIsNone(t['new']['omit_min_m'])
        self.assertIsNone(t['new']['largest_error_share_pct'])

    def test_public_estimates(self):
        def read(name, extra=()):
            path = Path(__file__).resolve().parents[1]/'docs/metrics'/(name+'.csv')
            with path.open(encoding='utf8') as f:
                keys = ('profile', 'clock', 'axis', 'shift_m')+extra
                return {tuple(r[k] for k in keys): r for r in csv.DictReader(f)}

        data = read('projection_display', ('subset',))
        bearing = read('projection_bearing')
        report = read('report_projection')
        self.assertEqual(len(data), 152)
        self.assertEqual(len(bearing), 40)
        for key, row in bearing.items():
            total = data[key+('all',)]
            for field in ('correct_sign', 'contributing', 'median_estimate_m', 'median_abs_m', 'p90_abs_m',
                          'mae_m', 'equal_passage_mae_m', 'omit_min_m', 'omit_max_m'):
                self.assertEqual(total[field], row[field])
            self.assertEqual(total['estimates'], row['usable'])
            self.assertEqual(total['selected'], report[key]['usable'])
            warned = data[key+('warned',)]
            quiet = data[key+('quiet',)]
            self.assertEqual(warned['selected'], report[key]['warnings'])
            for col in ('estimates', 'selected', 'missing', 'at_least_25'):
                self.assertEqual(int(total[col]), int(warned[col])+int(quiet[col]))
            if key[2] != 'control':
                self.assertEqual(data[key+('new',)]['selected'], report[key]['gained_alerts'])
        for key, row in data.items():
            self.assertEqual(int(row['estimates'])+int(row['missing']), int(row['selected']))
            if key[2] == 'right':
                self.assertEqual(sum(int(row[k]) for k in ('correct_sign', 'wrong_sign', 'zero_sign')),
                                 int(row['estimates']))
            if row['estimates'] == '0':
                self.assertEqual(row['mae_m'], '')
        control = data['guarded', 'shared', 'control', '0', 'warned']
        self.assertEqual((control['selected'], control['at_least_25']), ('756', '188'))

    def test_empty_and_zero_target(self):
        m = np.full((1, 1, 3), 15, 'u1')
        c = np.ones_like(m)
        x = np.full(c.shape, 26.)
        for arm in [('control', 0), ('along', -25)]:
            _, rows = summarize('guarded', 'shared', arm, [1], (m, c, x), (m, c))
            self.assertIsNone(rows[1]['mae_m'])
            self.assertIsNone(rows[0]['wrong_sign'])
            self.assertEqual(rows[0]['at_least_25'], 3)
            self.assertEqual(rows[0]['mae_m'], 26.)
            self.assertEqual(len(rows), 4 if arm[1] else 3)
        with self.assertRaises(ValueError):
            summarize('guarded', 'shared', ('along', 25), [1], (m, c*0, x), (m, c))
