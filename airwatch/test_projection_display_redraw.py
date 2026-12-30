"""Two-sided probabilities and paired selection under a fresh draw of report errors."""
import unittest
from statistics import NormalDist

import numpy as np

from .projection_display_redraw import Z, outside, replay, summarize
from .projection_display_uncertainty import replay as original


class Redraw(unittest.TestCase):
    def test_tails_and_missing(self):
        mu = np.array([0., Z, -2*Z, np.nan, 99.])
        sd = np.array([1., 1., 2., np.nan, 2.])
        edge = .5+NormalDist().cdf(-2*Z)
        np.testing.assert_allclose(outside(mu, sd), [.05, edge, edge, np.nan, 1.], atol=1e-14)
        for bad in [0., -1., np.nan, np.inf]:
            sd[0] = bad
            with self.assertRaises(ValueError):
                outside(mu, sd)

    def test_center_and_orientation(self):
        mask = np.array([[9, 15, 8]], dtype='u1')
        bearing = np.tile([0., 1.], (1, 12, 1))
        truth = np.tile([5., 200.], (1, 12, 1))
        truth[0, :, 1] -= np.arange(12)*10.
        noise = np.tile([1., 0.], (1, 12, 1))
        noise[0, 1:3, 0] = 50.
        prior = original(mask, bearing, bearing, truth+noise, noise)
        data = replay(mask, bearing, bearing, truth+noise, noise, prior)
        np.testing.assert_allclose(data[0, :2, 0, 0], -6.)
        np.testing.assert_allclose(data[0, :2, 0, 2], -5.)
        np.testing.assert_allclose(data[0, :2, 2, 3], .05)
        self.assertTrue(np.isnan(data[0, 2]).all())
        prior[0, 1, 0, 1] += .2
        with self.assertRaises(AssertionError):
            replay(mask, bearing, bearing, truth+noise, noise, prior)

    def test_public_pairs(self):
        import csv
        from pathlib import Path

        def read(name):
            path = Path(__file__).resolve().parents[1]/'docs/metrics'/('projection_display_'+name+'.csv')
            with path.open(encoding='utf8') as f:
                rows = [r for r in csv.DictReader(f) if r.get('method', 'correlated') == 'correlated']
            data = {tuple(r[k] for k in ('profile', 'clock', 'sample', 'subset', 'stage')): r for r in rows}
            self.assertEqual(len(data), len(rows))
            return data

        before, data = read('uncertainty'), read('redraw')
        self.assertEqual(before.keys(), data.keys())
        self.assertEqual(len(data), 81)
        for key, r in data.items():
            for col in ('scheduled', 'usable', 'paired', 'outside', 'contributing'):
                self.assertEqual(r[col], before[key][col])
            self.assertEqual(r['observed_pct'], before[key]['pooled_pct'])
            n, now, new = (float(r[k]) for k in ('paired', 'outside', 'expected'))
            self.assertAlmostEqual(new-now, float(r['expected_entry'])-float(r['expected_exit']), delta=2e-6)
            self.assertAlmostEqual(100*new/n, float(r['expected_pct']), delta=1e-6)
            self.assertAlmostEqual(100*(now-new)/n, float(r['difference_pp']), delta=1e-6)
            self.assertLessEqual(float(r['omit_min_pp']), float(r['equal_difference_pp']))
            self.assertLessEqual(float(r['equal_difference_pp']), float(r['omit_max_pp']))
            if key[-1] == 'epoch':
                self.assertEqual(float(r['expected_pct']), 5.)
                self.assertAlmostEqual(float(r['expected_exit']), .95*now, places=6)
                self.assertAlmostEqual(float(r['expected_entry']), .05*(n-now), places=6)
            if key[-2] == 'all':
                for col in ('paired', 'outside', 'expected', 'expected_exit', 'expected_entry'):
                    total = sum(float(data[key[:3]+(s, key[-1])][col]) for s in ('quiet', 'warned'))
                    self.assertAlmostEqual(total, float(r[col]), delta=2e-6)

    def test_transitions(self):
        code = np.array([[[1, 2, 0]], [[2, 2, 1]]])
        data = np.tile([0., 1., 0., .05], (*code.shape, 3, 1))
        data[0, 0, 1, 0] = [3., 1., 2., .6]
        data[1, 0, 0, 0, 3] = .15
        data[code == 0] = np.nan
        rows = list(summarize('t', 'a', np.array([1, 2]), code, data, np.ones(2, bool), 'full'))
        row, = [r for r in rows if (r['subset'], r['stage']) == ('warned', 'measured')]
        self.assertEqual((row['scheduled'], row['usable'], row['paired'], row['outside']), (6, 5, 3, 1))
        self.assertEqual((row['expected_exit'], row['expected_entry'], row['expected']), (.4, .2, .8))
        self.assertEqual((row['equal_difference_pp'], row['omit_min_pp'], row['omit_max_pp']), (15., -10., 40.))
        rows = list(summarize('t', 'a', np.array([1, 2]), code, data, np.zeros(2, bool), 'empty'))
        self.assertTrue(all(r['paired'] == 0 and r['difference_pp'] is None for r in rows))
