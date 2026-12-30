"""Check report-time gaps, metric units, model rotations and fixed support."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_vector_covariance import RHO, compare, covariance, summarize


class Covariance(unittest.TestCase):
    def test_scheduled_gap(self):
        a = np.array([[[1., 0.], [0., 0.], [1., 0.], [0., 1.]]])
        k = covariance(a)[0]
        self.assertAlmostEqual(k[2, 0], 9*RHO**2)
        self.assertEqual(k[0, 3], 0.)
        np.testing.assert_array_equal(k[1], 0.)
        with self.assertRaises(ValueError):
            covariance(a, rho=1.)

    def test_two_axes(self):
        b = np.array([[[0., 1.], [1., 0.]]])
        rel = np.array([[[3., 12.], [11., 6.]]])
        use = np.ones((1, 2), bool)
        axis = np.array([[1., 0.]])
        x = compare(b, rel, use, axis)
        np.testing.assert_allclose(x[0], [[3., 6., 9., 0., 9., 3., 3., 5.]]*3, atol=1e-12)

    def test_gap_and_rotation(self):
        b = np.array([[[0., 1.], [np.nan, np.nan], [0., 1.], [1., 0.]]])
        rel = np.array([[[4., 7.]]*4])
        use = np.array([[True, False, True, True]])
        axis = np.array([[0., 1.]])
        x = compare(b, rel, use, axis)
        self.assertAlmostEqual(x[0, 0, 2], 9*(1+RHO**2)/2)
        self.assertAlmostEqual(x[0, 1, 2], 4.5)
        rotation = np.array([[.8, .6], [-.6, .8]])
        y = compare(b @ rotation, rel @ rotation, use, axis @ rotation)
        np.testing.assert_allclose(x[..., :2] @ rotation, y[..., :2], atol=1e-10)
        np.testing.assert_allclose(x[..., 5:], y[..., 5:], atol=1e-10)
        with self.assertRaises(ValueError):
            compare(b, rel, ~use, axis)

    def test_undefined(self):
        a = np.ones((2, 12, 2))*[1., 0.]
        use = np.ones((2, 12), bool)
        use[1] = False
        data = compare(a, a, use, a[:, 0])
        self.assertTrue(np.isnan(data).all())
        masks = np.array([[[15, 15, 15], [0, 0, 0]]], 'u1')
        groups = np.array([1])
        rows = summarize('p', 's', 'v', masks, data[None], groups, groups)
        self.assertEqual(rows[1]['empty'], 1)
        self.assertEqual(rows[0]['unavailable_fit'], 1)
        self.assertIsNone(rows[2]['outside_pct'])

    def test_aggregate(self):
        root = Path(__file__).resolve().parents[1]/'docs/metrics'
        def read(stem):
            with (root/('projection_vector_'+stem+'.csv')).open(encoding='utf8') as f:
                return list(csv.DictReader(f))

        base = {(r['profile'], r['clock'], r['stage']): r for r in read('limits')
                if r['baseline'] == 'measured'}
        rows = read('covariance')
        panel = {(r['profile'], r['clock'], r['stage'], r['method']): r for r in rows}
        self.assertEqual(len(panel), 48)
        self.assertEqual(len(rows), len(panel))
        for k, r in panel.items():
            parent = base[k[:3]]
            ordinary = panel[*k[:3], 'ordinary']
            for field in ('histories', 'empty', 'partial', 'complete'):
                self.assertEqual(r[field], parent[field])
            self.assertEqual(r['paired'], ordinary['paired'])
            self.assertEqual(int(r['paired']), int(r['lower'])+int(r['tied'])+int(r['higher']))
            self.assertEqual(int(r['outside'])-int(ordinary['outside']), int(r['new'])-int(r['cleared']))
            if k[-1] != 'generalized' and r['paired'] == parent['common']:
                self.assertEqual(r['median_error_m'], parent['error_median_m'])
                self.assertEqual(r['tied'], r['paired'])
