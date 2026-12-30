"""Test ties, missing support, passage denominators and paired criterion outcomes."""
import unittest

import numpy as np

from .projection_common_transfer import SHAPE, decisions, metrics, row


class Transfer(unittest.TestCase):
    def test_strict_vs_inclusive(self):
        delta = np.zeros((*SHAPE, 2))
        delta[..., 0] = 5.
        mask = np.full(SHAPE, 15, 'u1')
        mask[1, 0, 0, 0] = 13
        delta[1, 0, 0, 0] = [8., 0.]
        delta[1, 0, 0, 1] = [7., 0.]
        mask[:, 0, 0, 2] = 1
        delta[:, 0, 0, 2] = np.nan
        codes, counts = decisions(delta, mask, 5., 7.)
        np.testing.assert_array_equal(codes[:, 0, 0, 0], [[2, 2, 0], [1, 1, 0], [1, 1, 0]])
        np.testing.assert_array_equal(counts[1, 1, 0], [287, 2, 286, 286, 1, 0])
        np.testing.assert_array_equal(counts[2, 1, 0], [287, 1, 286, 286, 0, 0])
        with self.assertRaises(ValueError):
            decisions(delta, np.full_like(mask, 15), 5., 7.)

    def test_equal_passage_and_criteria(self):
        x = np.empty((3, 3, 65, 6), int)
        x[:, 0] = [200, 0, 200, 200, 0, 0]
        x[0, 0] = [200, 30, 200, 170, 0, 0]
        x[:, 1:] = [200, 180, 200, 200, 180, 0]
        x[0, 1:] = [200, 180, 200, 170, 150, 0]
        m = metrics(x, np.array([1, 2, 2]))
        np.testing.assert_allclose(m['control', 'response_pct'], 5.)
        np.testing.assert_allclose(m['control', 'equal_response_pct'], 7.5)
        np.testing.assert_array_equal(m['control', 'every_passage_ok'], np.zeros(65))
        np.testing.assert_array_equal(m['right', 'all_ok'], np.ones(65))
        x[1, 2, 0, 1] -= 1
        x[1, 2, 0, 4] -= 1
        self.assertEqual(metrics(x, np.array([1, 2, 2]))['right', 'all_ok'][0], 0)

    def test_published_replay(self):
        import csv
        from pathlib import Path

        def read(name):
            path = Path(__file__).resolve().parents[1]/'docs/metrics'/('projection_'+name+'.csv')
            with path.open(encoding='utf8') as f:
                return list(csv.DictReader(f))

        data = read('common_transfer')
        records = {(r['clock'], r['rule'], r['axis'], r['measure']): r for r in data}
        self.assertEqual(len(data), len(records))
        self.assertEqual(len(records), 570)
        for (clock, rule, axis, field), r in records.items():
            self.assertEqual((r['scheduled'], r['repeats']), ('15840', '64'))
            self.assertAlmostEqual(float(r['sd']), float(r['mcse'])*8, delta=5e-8)
            if r['passed']:
                self.assertAlmostEqual(float(r['average'])*64, int(r['passed']), delta=4e-7)
            if r['added']:
                self.assertAlmostEqual(float(r['average'])*64, int(r['added'])-int(r['removed']), delta=4e-7)
            if clock == 'late_minus_shared':
                a, b = ('late100', rule), ('shared', rule)
            elif '_minus_' in rule:
                a, b = [(clock, k) for k in rule.split('_minus_')]
            else:
                continue
            for col in ('original', 'average'):
                difference = float(records[a+(axis, field)][col])-float(records[b+(axis, field)][col])
                self.assertAlmostEqual(difference, float(r[col]), delta=2e-8)
        for r in read('repeats'):
            if (r['endpoint'] == 'window_event' and r['scale'] == 'count'
                    and r['axis'] in ('control', 'along', 'right')):
                field = 'warnings' if r['axis'] == 'control' else 'gained'
                actual = records[r['clock'], 'fixed', r['axis'], field]
                for col in ('original', 'average', 'sd', 'low', 'high', 'mcse'):
                    self.assertEqual(actual[col], r[col])
        for r in read('common_threshold'):
            if (r['profile'], r['clock']) != ('guarded', 'shared') or r['shift_m'] not in ('0', '25'):
                continue
            for field in ('usable', 'warnings', 'coverage_pct', 'response_pct'):
                value = records['shared', 'original', r['axis'], field]['original']
                self.assertAlmostEqual(float(value), float(r[field]), delta=6e-7)
        for rule, n in [('fixed', 0), ('original', 57), ('other_passages', 48)]:
            self.assertEqual(int(records['shared', rule, 'control', 'control_ok']['passed']), n)
            self.assertEqual(int(records['shared', rule, 'right', 'all_ok']['passed']), n)
            self.assertEqual(int(records['shared', rule, 'along', 'all_ok']['passed']), 0)

    def test_paired_criteria(self):
        x = np.array([1]+[-1]*8+[0]*40+[1]*16)
        r = row('c', 'r', 'control', 'control_ok', x, True)
        self.assertEqual((r['passed'], r['added'], r['removed']), (None, 16, 8))
        self.assertEqual(r['average'], .125)
