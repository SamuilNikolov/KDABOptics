"""Hand checks for different recording counts and optical coverage."""
import unittest

import numpy as np

from .projection_common_weight import FIELDS, rates, summarize


class WarningWeights(unittest.TestCase):
    def test_published_weights(self):
        import csv
        from pathlib import Path

        def read(name):
            path = Path(__file__).resolve().parents[1]/'docs/metrics'/('projection_'+name+'.csv')
            with path.open(encoding='utf8') as f:
                return list(csv.DictReader(f))

        source = read('common_weight')
        rows = {(r['clock'], r['rule'], r['sample'], r['measure']): r for r in source}
        self.assertEqual(len(source), len(rows))
        self.assertEqual(len(rows), 252)
        columns = ('original', 'average', 'sd', 'low', 'high', 'mcse')
        mapping = dict(response_pct='pooled_pct', equal_response_pct='passage_mean_pct',
                       warnings='warnings', usable='usable')
        for r in read('common_transfer'):
            k = r['clock'], r['rule']
            if (r['clock'] in ('shared', 'late100') and '_minus_' not in r['rule']
                    and r['axis'] == 'control' and r['measure'] in mapping):
                for col in columns:
                    self.assertEqual(r[col], rows[k+('full', mapping[r['measure']])][col])
        for r in read('thresholds'):
            if (r['rule'] == 'fixed' and r['profile'] == 'guarded' and r['axis'] == 'control'
                    and r['clock'] in ('shared', 'late100')):
                result = rows[r['clock'], 'fixed', 'full', 'scheduled_ratio_pct']
                self.assertAlmostEqual(100*float(r['balanced_response']), float(result['original']), places=7)
        for (clock, rule, sample, field), r in rows.items():
            for col in ('original', 'average'):
                def value(which, name):
                    return float(rows[clock, rule, which, name][col])
                if sample == 'change':
                    self.assertAlmostEqual(float(r[col]), value('without_recording', field)-value('full', field),
                                           delta=2e-8)
                if sample in ('full', 'without_recording') and field == 'difference_pp':
                    self.assertAlmostEqual(float(r[col]), value(sample, 'recording_count_pp')
                                           +value(sample, 'coverage_pp'), delta=2e-8)
                    self.assertAlmostEqual(float(r[col]), value(sample, 'passage_mean_pct')
                                           -value(sample, 'pooled_pct'), delta=2e-8)
        self.assertGreater(float(rows['shared', 'original', 'omit_min', 'difference_pp']['low']), 0.)

    def test_denominators(self):
        counts = np.tile(np.array([[50, 25], [100, 0], [100, 0]])[:, None, :], (1, 65, 1))
        values = rates(counts, np.array([1, 2, 2]))
        q = dict(zip(FIELDS, values[:, 0], strict=True))
        self.assertEqual(q['pooled_pct'], 10.)
        self.assertAlmostEqual(q['scheduled_ratio_pct'], 100./6.)
        self.assertEqual(q['passage_mean_pct'], 25.)
        self.assertAlmostEqual(q['recording_count_pp']+q['coverage_pp'], q['difference_pp'])
        counts[0, 1] = 0
        with self.assertRaises(ValueError):
            rates(counts, np.array([1, 2, 2]))

    def test_boundary_and_omissions(self):
        counts = np.tile(np.array([[10, 1], [10, 0]])[:, None, :], (1, 65, 1))
        v = rates(counts, np.array([1, 2]))
        values = np.tile(v[None], (11, 1, 1))
        values[2, 5, 1] = 5.1
        z = {(r['sample'], r['measure']): r for r in summarize('clock', 'rule', values)}
        self.assertEqual(z['full', 'passage_mean_pct']['passed'], 64)
        self.assertEqual(z['omit_max', 'scheduled_ratio_pct']['passed'], 63)
        self.assertEqual(z['omit_min', 'scheduled_ratio_pct']['passed'], 64)
        self.assertIsNone(z['change', 'pooled_pct']['passed'])
