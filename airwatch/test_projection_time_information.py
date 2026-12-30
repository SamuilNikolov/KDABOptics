"""Information from hypothetical age stamps, including common clock error."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_time_information import age_distance, evaluate, probabilities


class TimeInformation(unittest.TestCase):
    def test_limit_cases(self):
        n = np.arange(13)
        np.testing.assert_allclose(age_distance(n, .1, 100, 0.), np.sqrt(n))
        np.testing.assert_allclose(age_distance(n, .1, 100, 1.), n > 0)
        np.testing.assert_allclose(age_distance(n, .1, 100, .5), np.sqrt(2.*n/(1+n)))
        self.assertAlmostEqual(probabilities(np.array([1.]))[0], .3085375387259869)
        for fraction in (0., .5, 1.):
            for m in (1, 2, 5, 12):
                cov = (1.-fraction)*np.eye(m)+fraction*np.ones((m, m))
                expected = np.sqrt(np.linalg.pinv(cov).sum())
                self.assertAlmostEqual(age_distance(np.array([m]), .1, 100., fraction)[0], expected)

    def test_empty_placement_and_monotonicity(self):
        n = np.array([0, 1, 7])
        p = np.array([0., .9, .8])
        d, a, b = evaluate(n, p, .1)
        np.testing.assert_equal(a[..., 0], .5)
        np.testing.assert_equal(b[..., 0], .5)
        np.testing.assert_equal(d[:, 0, 1], d[:, -1, 1])
        self.assertTrue(np.all(b <= a))
        self.assertTrue(np.all(b[:, 0] <= b[:, -1]))
        self.assertTrue(np.all(b[0] <= b[-1]))
        p[0] = .25
        with self.assertRaises(ValueError):
            evaluate(n, p, .1)
        for sd, frac in ((0., 0.), (-10., 1.), (100., -1.), (100., 1.1)):
            with self.assertRaises(ValueError):
                age_distance(n, .1, sd, frac)

    def test_public(self):
        folder = Path(__file__).resolve().parents[1]/'docs/metrics'
        with (folder/'projection_ideal.csv').open() as f:
            base = {(v['lag_ms'], v['receipts']): v for v in csv.DictReader(f)
                    if v['contrast'] == 'velocity' and v['coordinates'] == 'xyz' and v['schedule'] == 'received'}
        with (folder/'projection_time_information.csv').open() as f:
            data = list(csv.DictReader(f))
        def key(v):
            return v['lag_ms'], v['receipts'], v['sd_ms'], float(v['shared_variance'])
        rows = {key(v): v for v in data}
        self.assertEqual((len(data), len(rows)), (60, 60))
        for (lag, n, sd, fraction), r in rows.items():
            parent = base[lag, n]
            for k in ('observations', 'empty', 'sequences'):
                self.assertEqual(r[k], parent[k])
            self.assertEqual(r['position_pct_mean'], parent['correct_pct_mean'])
            now = float(r['combined_pct_mean'])
            self.assertAlmostEqual(now, 100.*(1.-float(r['combined_error'])))
            self.assertAlmostEqual(now-float(r['position_pct_mean']), float(r['gain_pp_mean']))
            ref = float(rows[lag, n, sd, 0.]['combined_pct_mean'])
            self.assertAlmostEqual(ref-now, float(r['shared_cost_pp_mean']))
        for fraction, target in [(0., 94.292089), (.5, 74.994189), (1., 69.156215)]:
            v = rows['100', '12', '100', fraction]
            self.assertAlmostEqual(float(v['combined_pct_mean']), target, places=5)
