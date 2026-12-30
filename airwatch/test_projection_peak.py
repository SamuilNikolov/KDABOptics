"""Calibrating maxima never treats an unavailable window as a quiet observation."""
import unittest

import numpy as np

from .projection_peak import SHAPE, decide, fit, peak


class Peak(unittest.TestCase):
    def test_published_comparisons(self):
        import csv
        from pathlib import Path

        def read(name):
            path = Path(__file__).resolve().parents[1]/'docs/metrics'/('projection_'+name+'.csv')
            with path.open(encoding='utf8') as f:
                return list(csv.DictReader(f))

        source = read('peak')
        data = {(r['clock'], r['rule'], r['axis'], r['measure']): r for r in source}
        self.assertEqual(len(source), len(data))
        self.assertEqual(len(data), 280)
        columns = ('original', 'average', 'sd', 'low', 'high', 'mcse')
        for r in read('common_encounter'):
            if r['rule'] != 'original' or r['clock'] not in ('shared', 'late100'):
                continue
            field = r['measure']
            if r['axis'] == 'control':
                field = dict(complete='complete_count', unobserved='empty', incomplete='partial_count',
                             incomplete_warning='partial_warnings', complete_warning='complete_warnings',
                             mean_encounter_pct='mean_complete_pct', encounter_pct='complete_pct').get(field)
            if field and (r['clock'], 'window', r['axis'], field) in data:
                row = data[r['clock'], 'window', r['axis'], field]
                for col in columns:
                    self.assertEqual(r[col], row[col])
        for (clock, rule, axis, field), r in data.items():
            ref = data['shared', rule, 'control', 'complete_count']
            for col in ('min_boundary', 'max_boundary'):
                self.assertEqual(ref[col], r[col])
            if r['passed']:
                self.assertAlmostEqual(int(r['passed']), float(r['average'])*64, delta=4.e-7)
            if axis == 'control' and field == 'available_count':
                for col in ('original', 'average'):
                    def n(k):
                        return float(data[clock, rule, axis, k][col])
                    self.assertEqual(n('empty')+n('partial_count')+n('complete_count'), 5280)
                    self.assertEqual(n('available_warnings'), n('partial_warnings')+n('complete_warnings'))
        for rule in ('complete', 'available'):
            def original(name):
                return float(data['shared', rule, 'control', rule+'_'+name]['original'])
            self.assertEqual(original('warnings'), original('count')//20)
        self.assertEqual(data['shared', 'complete', 'control', 'complete_ok']['passed'], '38')
        self.assertEqual(data['shared', 'available', 'control', 'available_ok']['passed'], '33')

    def test_partial_data(self):
        x = np.array([[np.nan]*3, [0., np.nan, 3.], [1., 5., 4.]])
        np.testing.assert_array_equal(peak(x), [np.nan, 3., 5.])
        with self.assertRaises(ValueError):
            peak(np.array([[np.inf, np.nan, np.nan]]))

    def test_group_cutoff(self):
        x = np.ones((3, 96, 3))
        x[0, :20, 1] = 50.
        x[2, :30, 2] = np.nan
        x[2, :30, 0] = 100.
        x[1, 0, :] = np.nan
        result = fit(x, np.array([1, 1, 2]))
        self.assertEqual(result['complete', 0]['boundary'], 50.)
        self.assertEqual(result['available', 0]['boundary'], 100.)
        self.assertEqual(result['window', 0]['boundary'], 50.)
        self.assertEqual(result['other_passages', 1]['boundary'], 1.)
        self.assertEqual(result['other_passages', 2]['boundary'], 50.)
        self.assertEqual(result['complete', 0]['controls'], 257)
        self.assertEqual(result['available', 0]['controls'], 287)
        self.assertEqual(result['window', 0]['controls'], 831)

    def test_ties_and_changed_membership(self):
        x = np.ones(SHAPE)
        mask = np.full(SHAPE, 15, 'u1')
        x[:, 0, 0, 0] = 2.
        x[1, 0, 0, 1] = 5.
        x[2, 0, 0, 2] = 7.
        mask[2, 0, 0, 2] = 3
        limits = np.array([2., 4., 5., 6.])
        maximum, code, data = decide(x, mask, limits)
        np.testing.assert_array_equal(maximum[:, 0, 0], [2., 5., 7.])
        np.testing.assert_array_equal(code[:, 1, 0, 0, 1], [2, 2, 1, 1])
        np.testing.assert_array_equal(data[:, 1, 0, 0, 3], [1, 1, 0, 0])
        np.testing.assert_array_equal(data[:, 2, 0, 0, 2], np.zeros(4))
