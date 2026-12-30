"""Boundary ties, support changes and nonmonotone response across displacement levels."""
import unittest

import numpy as np

from .projection_common_threshold import boundary, compare, tail
from .report_projection import CASES


class CommonThreshold(unittest.TestCase):
    def test_public_boundary(self):
        import csv
        from pathlib import Path

        def read(name):
            path = Path(__file__).resolve().parents[1]/'docs/metrics'/(name+'.csv')
            with path.open(encoding='utf8') as f:
                rows = list(csv.DictReader(f))
            data = {(r['profile'], r['clock'], r['axis'], int(r['shift_m'])): r for r in rows}
            self.assertEqual(len(data), len(rows))
            return data

        before, data = read('report_projection'), read('projection_common_threshold')
        self.assertEqual(before.keys(), data.keys())
        self.assertEqual(len(data), 264)
        for key, r in data.items():
            first = before[key]
            base = data[key[:2]+('control', 0)]
            for col in ('boundary', 'controls', 'budget', 'tied', 'control_warnings'):
                self.assertEqual(r[col], base[col])
            for new, old in [('fixed_warnings', 'warnings'), ('paired', 'matched'),
                             ('scheduled', 'windows'), ('usable', 'usable')]:
                self.assertEqual(r[new], first[old])
            def value(k):
                return int(r[k])
            self.assertLessEqual(value('control_warnings'), value('budget'))
            self.assertGreater(value('control_warnings')+value('tied'), value('budget'))
            self.assertEqual(value('budget'), value('controls')//20)
            self.assertEqual(value('controls')+value('gained_support')-value('lost_support'), value('usable'))
            self.assertEqual(value('paired')+value('changed')+value('gained_support'), value('usable'))
            self.assertEqual(value('warnings'), value('paired')-value('quiet')+value('gained')-value('cleared')
                             +value('changed_warnings')+value('gained_support_warnings'))
            self.assertEqual(value('coverage_ok'), 3*value('usable') >= 2*value('scheduled'))
            self.assertEqual(value('response_ok'), 10*value('warnings') >= 9*value('usable') > 0)
            if key[-1]:
                same = [v for k, v in data.items() if k[:3] == key[:3] and k[-1]*key[-1] > 0
                        and abs(k[-1]) >= abs(key[-1])]
                self.assertEqual(value('through_ok'), all(x['level_ok'] == '1' for x in same))
            else:
                self.assertEqual(value('warnings'), value('control_warnings'))
        key = ('guarded', 'shared')
        self.assertEqual([data[key+(s, 25)]['warnings'] for s in ('along', 'right')], ['1196', '11102'])

    def test_strict_boundary(self):
        values = np.array([0.]*37+[1., 1., 2., np.nan])
        limit = boundary(values)
        self.assertEqual(limit, dict(boundary=1., controls=40, budget=2, tied=2, control_warnings=1))
        above = np.nextafter(1., np.inf)
        values[-4] = above
        self.assertEqual(boundary(values)['control_warnings'], 2)
        self.assertEqual(boundary(values[:19])['control_warnings'], 0)
        for x in ([np.nan], [np.inf], [-1.]):
            with self.assertRaises(ValueError):
                boundary(np.array(x))

    def test_membership(self):
        s = np.array([[1., 1.1, np.nan, 2., 2., np.nan]])
        c = np.array([[1.1, 1., 2., 1., np.nan, np.nan]])
        m = np.array([[3, 5, 1, 7, 9, 0]], dtype='u1')
        n = np.array([[3, 5, 6, 3, 1, 0]], dtype='u1')
        code, r = compare(s, m, c, n, 1.)
        np.testing.assert_array_equal(code, [[1, 2, 0, 2, 2, 0]])
        self.assertEqual([r[k] for k in ('paired', 'gained', 'cleared', 'lost_support', 'changed',
                                         'changed_warnings', 'gained_support', 'gained_support_warnings')],
                         [2, 1, 1, 1, 1, 1, 1, 1])
        self.assertEqual((r['coverage_ok'], r['response_ok']), (1, 0))
        m[0, 2] = 15
        with self.assertRaises(ValueError):
            compare(s, m, c, n, 1.)

    def test_tail(self):
        rows = {k: dict(coverage_ok=1, response_ok=1) for k in CASES}
        rows['right', 60]['coverage_ok'] = 0
        rows['along', -100]['response_ok'] = 0
        result = tail(rows)
        self.assertEqual(result['right', 40], (1, 0))
        self.assertEqual(result['right', 60], (0, 0))
        self.assertEqual(result['right', 100], (1, 1))
        self.assertEqual(result['right', -40], (1, 1))
        self.assertEqual(result['along', -5], (1, 0))
