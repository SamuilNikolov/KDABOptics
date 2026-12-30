"""Matched time windows, repeated alerts and passage denominators."""
import unittest

import numpy as np

from .projection_common_encounter import SHAPE, metrics, outcomes, paired


class Encounters(unittest.TestCase):
    def test_support_transitions(self):
        code = np.ones((3, *SHAPE), 'u1')
        mask = np.full(SHAPE, 15, 'u1')
        code[:, 0, 0, 0] = [2, 2, 2]
        code[:, 0, 0, 1] = [2, 1, 2]
        code[:, 0, 0, 2] = [1, 1, 2]
        code[:, :, 0, 3] = [2, 0, 2]
        mask[:, 0, 3, 1] = 8
        code[:, 1, 0, :6, 0] = 2
        mask[1, 0, 4, 1] = 9
        data = outcomes(code, mask)
        z = metrics(data[:1], np.array([1]))
        r = z['control']
        self.assertEqual([r[k][0] for k in ('complete', 'complete_blocks_warned', 'complete_warning',
                                           'extra', 'incomplete_warning')], [95, 6, 3, 3, 1])
        self.assertAlmostEqual(r['encounter_pct'][0], 300/95)
        self.assertAlmostEqual(r['complete_window_pct'][0], 600/285)
        self.assertEqual([z['along'][k][0] for k in ('missing', 'warned_control', 'changed_membership',
                                                      'eligible', 'event')], [1, 3, 1, 91, 1])
        mask[1, 0, 3, 1] = 3
        with self.assertRaises(ValueError):
            outcomes(code, mask)

    def test_denominator_and_threshold(self):
        code = np.ones((3, *SHAPE), 'u1')
        code[:, 0, 0, :5, 0] = 2
        code[:, 0, 1] = 2
        counts = outcomes(code, np.full(SHAPE, 15, 'u1'))
        stats = metrics(counts[:1], np.array([1]))
        self.assertTrue(stats['control']['lost_at_encounter'][0])
        self.assertFalse(stats['control']['encounter_ok'][0])
        self.assertTrue(np.isnan(stats['right']['conditional_pct'][1]))
        self.assertEqual(stats['right']['contributing'][1], 0)

    def test_published_counts(self):
        import csv
        from pathlib import Path

        def read(name):
            path = Path(__file__).resolve().parents[1]/'docs/metrics'/('projection_'+name+'.csv')
            with path.open(encoding='utf8') as f:
                return list(csv.DictReader(f))

        source = read('common_encounter')
        rows = {(r['clock'], r['rule'], r['axis'], r['measure']): r for r in source}
        self.assertEqual(len(source), len(rows))
        self.assertEqual(len(rows), 420)
        for key, r in rows.items():
            self.assertEqual((r['scheduled'], r['repeats']), ('5280', '64'))
            if r['panels_true']:
                self.assertAlmostEqual(float(r['average'])*64, int(r['panels_true']), delta=4.e-7)
            if key[-1] == 'complete_blocks_warned':
                for col in ('original', 'average'):
                    def n(k):
                        return float(rows[key[:3]+(k,)][col])
                    self.assertEqual(n('extra'), n('seen3_warn2')+2*n('seen3_warn3'))
                    self.assertEqual(float(r[col]), n('extra')+n('complete_warning'))
        for r in read('encounter'):
            if r['profile'] != 'guarded' or r['clock'] not in ('shared', 'late100') or r['shift_m'] not in ('0', '25'):
                continue
            if r['axis'] == 'control':
                mapping = {k: k for k in ('unobserved', 'incomplete', 'complete', 'complete_warning',
                                           'incomplete_warning', 'blocks_usable', 'blocks_warned')}
                mapping.update({k: k for k in r if k.startswith('seen')})
            else:
                mapping = {'full_new': 'event', 'full_quiet_control': 'eligible', 'full_new_pct': 'yield_pct',
                           'full_conditional_pct': 'conditional_pct'}
            for old, new in mapping.items():
                a = rows[r['clock'], 'fixed', r['axis'], new]
                self.assertAlmostEqual(float(a['original']), float(r[old]), delta=6e-7)
        for r in read('repeats'):
            if (r['clock'] not in ('shared', 'late100') or r['scale'] != 'count'
                    or r['endpoint'] != 'full_event' or r['axis'] not in ('control', 'along', 'right')):
                continue
            key = 'complete_warning' if r['axis'] == 'control' else 'event'
            current = rows[r['clock'], 'fixed', r['axis'], key]
            for col in ('original', 'average', 'sd', 'low', 'high', 'mcse'):
                self.assertEqual(current[col], r[col])
        for r in read('common_transfer'):
            if r['measure'] == 'control_ok' and r['passed']:
                self.assertEqual(rows[r['clock'], r['rule'], 'control', 'all_window_ok']['panels_true'], r['passed'])
        sample = ('shared', 'original', 'control')
        self.assertEqual(rows[sample+('lost_at_encounter',)]['panels_true'], '64')

    def test_common_eligibility(self):
        a = np.array([[[[3, 1, 1, 1], [3, 1, 1, 1], [3, 0, 1, 0], [3, 0, 1, 0]]]])
        b = np.array([[[[3, 0, 1, 0], [3, 2, 0, 0], [3, 1, 1, 1], [3, 1, 1, 1]]]])
        mask = np.array([[[True, True, True, False]]])
        z = paired(a, b, mask)
        self.assertEqual([z[k][0] for k in ('common', 'added', 'removed', 'common_pp')], [2, 1, 1, 0.])
