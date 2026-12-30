"""Known-mean Gaussian alternatives. The input is a single sequence, with receipt gaps."""
import csv
import math
from pathlib import Path
import unittest

import numpy as np

from .projection_ideal import RHO, differences, evaluate, innovation_distance, summarize


class Ideal(unittest.TestCase):
    def test_level_flight(self):
        v = np.tile([[42., -56.]], (1, 12, 1))
        p = np.zeros((1, 12, 3))
        q = p.copy()
        q[..., :2] = -.1*v
        delta = differences(p, q, v, .1)
        np.testing.assert_allclose(delta[1:3], 0., atol=1e-14)
        np.testing.assert_allclose(np.linalg.norm(delta[3], axis=-1), 18.)
        q[..., 2] += .5
        delta = differences(p, q, v, .1)
        d, prob = evaluate(delta, np.ones((1, 12), bool), 12)
        self.assertAlmostEqual(prob[1, 0, 0, 0, 0], .5)
        self.assertLess(prob[1, 0, 1, 0, 0], .5)
        np.testing.assert_allclose(d[:, 0], d[:, 1])

    def test_gap(self):
        delta = np.zeros((1, 2, 4, 3))
        delta[..., 0] = 3.
        keep = np.array([[True, False, True, False], [False, True, True, False]])
        vals = innovation_distance(delta, keep)
        np.testing.assert_allclose(vals[0, :, 0], [2./(1.+RHO**2), 2./(1.+RHO)])
        np.testing.assert_equal(innovation_distance(delta, keep, 0.)[0, :, 0], 2.)
        for first in (0, 2):
            delta[0, 0, first] *= -2.
            corr = np.array([[1., RHO**2], [RHO**2, 1.]])
            x = delta[0, 0, ::2, 0]/3.
            self.assertAlmostEqual(innovation_distance(delta, keep)[0, 0, 0], x@np.linalg.solve(corr, x))

    def test_missing_and_single(self):
        delta = np.zeros((4, 1, 12, 3))
        delta[..., 2] = 10.
        kept = np.zeros((1, 12), bool)
        kept[0, 5] = True
        d, p = evaluate(delta, kept, 4)
        np.testing.assert_equal(d[0, 0, 1, 0], [0., 2., 0.])
        self.assertAlmostEqual(p[0, 0, 1, 0, 1], .5*math.erfc(1./math.sqrt(2.)))
        self.assertEqual(p[0, 0, 1, 0, 0], .5)
        np.testing.assert_equal(p[:, :, 0], .5)
        with self.assertRaises(ValueError):
            evaluate(delta, kept, 3)
        with self.assertRaises(ValueError):
            innovation_distance(delta, kept, 1.)
        with self.assertRaises(ValueError):
            innovation_distance(delta, kept.astype('u1'))
        with self.assertRaises(ValueError):
            list(summarize(.1, 4, kept[None], d[None], p[None], np.array([3])))

    def test_public(self):
        with (Path(__file__).resolve().parents[1]/'docs/metrics/projection_ideal.csv').open() as f:
            data = list(csv.DictReader(f))
        def key(r):
            return tuple(r[k] for k in ('lag_ms', 'receipts', 'contrast', 'schedule', 'coordinates'))
        rows = {key(r): r for r in data}
        self.assertEqual((len(data), len(rows)), (64, 64))
        for (lag, n, alt, sch, coord), r in rows.items():
            ref = rows[lag, n, alt, 'received', coord]
            full = rows[lag, n, alt, 'complete', coord]
            two = rows[lag, n, alt, sch, 'horizontal']
            three = rows[lag, n, alt, sch, 'xyz']
            self.assertEqual(int(r['observations']), 8744 if sch == 'received' else 10368)
            self.assertEqual(int(r['sequences'])*int(n), 10368)
            self.assertEqual(int(r['empty']), 3 if n == '4' and sch == 'received' else 0)
            self.assertAlmostEqual(100.*(1.-float(r['mean_error'])), float(r['correct_pct_mean']))
            for tag, a, b in [('height', two, three), ('restore', ref, full)]:
                gain = float(r[tag+'_gain_pp_mean'])
                self.assertGreaterEqual(gain, 0.)
                self.assertAlmostEqual(gain, float(b['correct_pct_mean'])-float(a['correct_pct_mean']))
        def correct(n, alt):
            return float(rows['100', n, alt, 'received', 'xyz']['correct_pct_mean'])
        self.assertAlmostEqual(correct('12', 'velocity'), 50.559907, places=5)
        self.assertAlmostEqual(correct('12', 'original'), 91.13546, places=5)
        self.assertAlmostEqual(correct('4', 'velocity'), 50.245755, places=5)
