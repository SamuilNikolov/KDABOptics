"""Hand checks for different recording mixes and absent common support."""
import unittest

import numpy as np

from .projection_peak_mix import describe, metrics, strata


class Mix(unittest.TestCase):
    def test_strata(self):
        code = np.zeros((65, 96, 3), 'u1')
        code[0, :4] = [[2, 0, 2], [1, 0, 0], [1, 1, 1], [1, 1, 2]]
        np.testing.assert_array_equal(strata(code)[0], [2, 1, 2, 1, 92])

    def test_same_mix(self):
        x = np.array([[10, 4, 5, 1, 81], [20, 2, 15, 3, 61], [0, 0, 80, 80, 16], [90, 0, 0, 0, 6]])
        stats = metrics(np.repeat(x[:, None], 65, axis=1))
        expected = dict(partial_pct=84., complete_pct=5., common_recordings=2, common_complete=30,
                        common_partial=20, common_partial_pct=20., standardized_complete_pct=17.5,
                        standardized_difference_pp=2.5, equal_difference_pp=-5.)
        for k, v in expected.items():
            np.testing.assert_allclose(stats[k], v)

    def test_published_support(self):
        import csv
        from pathlib import Path

        def read(name):
            path = Path(__file__).resolve().parents[1]/'docs/metrics'/('projection_'+name+'.csv')
            with path.open(encoding='utf8') as f:
                return list(csv.DictReader(f))

        source = read('peak_mix')
        rows = {(r['clock'], r['rule'], r['sample'], r['measure']): r for r in source}
        self.assertEqual(len(source), len(rows))
        self.assertEqual(len(rows), 440)
        mapping = dict(complete_count='complete', partial_count='partial', complete_warnings='complete_warnings',
                       partial_warnings='partial_warnings', complete_pct='complete_pct', partial_pct='partial_pct',
                       empty='empty')
        for r in read('peak'):
            if r['axis'] == 'control' and r['measure'] in mapping:
                cur = rows[r['clock'], r['rule'], 'full', mapping[r['measure']]]
                for col in ('original', 'average', 'sd', 'low', 'high', 'mcse'):
                    self.assertEqual(cur[col], r[col])
        for (clock, rule, sample, field), r in rows.items():
            self.assertEqual(r['defined'], '64')
            for col in ('original', 'average'):
                def value(which, key):
                    return float(rows[clock, rule, which, key][col])
                if sample == 'change':
                    self.assertAlmostEqual(float(r[col]), value('without_recording', field)-value('full', field),
                                           delta=2e-8)
                if field == 'standardized_difference_pp':
                    self.assertAlmostEqual(float(r[col]), value(sample, 'common_partial_pct')
                                           -value(sample, 'standardized_complete_pct'), delta=2e-8)
        row = rows['shared', 'complete', 'recording_share', 'partial_warnings_pct']
        self.assertAlmostEqual(float(row['original']), 9400/97, places=7)

    def test_missing(self):
        x = np.zeros((1, 65, 5), int)
        x[..., 4] = 96
        x[0, 2] = [70, 0, 20, 5, 6]
        row = describe(metrics(x)['standardized_difference_pp'])
        self.assertEqual((row['original'], row['defined'], row['average'], row['sd']), (None, 1, 25., None))
        x[0, 2, 3] = 21
        with self.assertRaises(ValueError):
            metrics(x)
