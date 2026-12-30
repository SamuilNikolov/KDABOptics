"""Paired selection across fresh error schedules with unavailable windows."""
import unittest

import numpy as np

from .projection_display_repeats import SHAPE, evaluate, metrics


class RepeatSelection(unittest.TestCase):
    def test_public_repeats(self):
        import csv
        from pathlib import Path

        def read(name):
            path = Path(__file__).resolve().parents[1]/'docs/metrics'/('projection_'+name+'.csv')
            with path.open(encoding='utf8') as f:
                return list(csv.DictReader(f))

        rows = read('display_repeats')
        stats = {(r['clock'], r['subset'], r['measure']): r for r in rows}
        self.assertEqual(len(stats), len(rows))
        self.assertEqual(len(rows), 64)
        for (clock, subset, measure), r in stats.items():
            self.assertEqual((r['repeats'], r['scheduled']), ('64', '15840'))
            self.assertLessEqual(float(r['low']), float(r['average']))
            self.assertLessEqual(float(r['average']), float(r['high']))
            self.assertAlmostEqual(float(r['mcse'])*8, float(r['sd']), delta=5e-8)
            for col in ('original', 'average'):
                if clock == 'late_minus_shared':
                    self.assertAlmostEqual(float(r[col]), float(stats['late100', subset, measure][col])
                                           -float(stats['shared', subset, measure][col]), delta=2e-8)
                if subset == 'warned_minus_quiet' and measure == 'pooled':
                    self.assertAlmostEqual(float(r[col]), float(stats[clock, 'warned', 'pooled'][col])
                                           -float(stats[clock, 'quiet', 'pooled'][col]), delta=2e-8)
        for r in read('repeats'):
            if r['scale'] == 'count' and r['axis'] == 'control' and r['endpoint'] in ('window_event', 'window_support'):
                key = 'all' if r['endpoint'] == 'window_support' else 'warned'
                for col in ('original', 'average', 'sd', 'low', 'high', 'mcse'):
                    self.assertEqual(r[col], stats[r['clock'], key, 'paired'][col])
        for r in read('display_uncertainty'):
            if ((r['profile'], r['sample'], r['stage'], r['method']) == ('guarded', 'full', 'epoch', 'correlated')
                    and r['clock'] in ('shared', 'late100')):
                for measure in ('paired', 'outside', 'pooled', 'equal', 'omit_min', 'omit_max'):
                    col = measure if measure in ('paired', 'outside') else measure+'_pct'
                    self.assertAlmostEqual(float(stats[r['clock'], r['subset'], measure]['original']),
                                           float(r[col]), delta=6e-7)
        for measure in ('pooled', 'equal', 'omit_min'):
            self.assertGreater(float(stats['shared', 'warned_minus_quiet', measure]['low']), 0.)

    def test_exact_plane(self):
        mask = np.full(SHAPE, 9, dtype='u1')
        code = np.ones(SHAPE, dtype='u1')
        code[..., 1] = 2
        code[..., 2] = 0
        mask[..., 2] = 1
        noise = np.tile([5., 30.], (65*96, 12, 1))
        noise[:, 0, 0] = -5.
        noise[:, 1, 0] = -40.
        data, stats = evaluate(mask, code, noise+[0., 25.], noise)
        np.testing.assert_allclose(data[..., 0, 0], 0.)
        np.testing.assert_allclose(data[..., 1, 0], 5.)
        np.testing.assert_allclose(data[..., 1, 1]**2, 4.5*(1.+.9**15))
        self.assertTrue(np.isnan(data[..., 2, :]).all())
        np.testing.assert_array_equal(stats[:, :, 0], [[192, 96], [96, 96], [96, 0]])
        code[0, 1, 2] = 2
        with self.assertRaises(ValueError):
            evaluate(mask, code, noise+[0., 25.], noise)

    def test_contrast_uses_common_passages(self):
        counts = np.zeros((3, 3, 2, 65), dtype=int)
        counts[:, 1:, :, :] = np.array([[[4, 1], [4, 0]], [[6, 3], [4, 1]], [[0, 0], [8, 4]]])[..., None]
        counts[:, 0] = counts[:, 1]+counts[:, 2]
        r = metrics(counts, np.arange(3))
        k = 'warned_minus_quiet'
        np.testing.assert_allclose(r[k, 'pooled'], 40.-100.*5/16)
        np.testing.assert_allclose(r[k, 'equal'], 25.)
        np.testing.assert_allclose(r[k, 'passages'], 2)
        np.testing.assert_allclose(r[k, 'omit_min'], 25.)
        np.testing.assert_allclose(r['quiet', 'passages'], 3)
        counts[0, 0, 0] += 1
        with self.assertRaises(ValueError):
            metrics(counts, np.arange(3))
