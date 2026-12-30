"""Exercise exact displacements and support restrictions in the substitution study."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_vector_limits import replay, summarize, unit


class Limits(unittest.TestCase):
    def setUp(self):
        self.mask = np.full((1, 3), 15, 'u1')
        self.truth = np.tile([[[-1., 10.], [1., 10.]]], (1, 6, 1))
        self.epoch = unit(self.truth)

    def rows(self, data):
        return summarize('a', 'b', self.mask[None], data[None], np.array([3]), np.array([0]))

    def test_exact(self):
        p = self.truth+[4., -3.]
        data, axes = replay(self.mask, self.epoch, self.epoch, p, self.truth)
        np.testing.assert_allclose(axes, [[0., 1.]])
        np.testing.assert_allclose(data[0, :3, :2], [[4., -3.]]*3)
        np.testing.assert_allclose(data[0, :3, 4:], [[-3., 4.]]*3)
        np.testing.assert_allclose(data[0, 3, :2], 0., atol=1e-12)
        r = self.rows(data)
        self.assertEqual(r[0]['perpendicular_median_m'], 4.)
        self.assertEqual(r[-1]['paired_median_m'], -5.)
        self.assertIsNone(r[-1]['parallel_larger'])
        self.assertIsNone(r[-1]['seed_low_m'])

    def test_incomplete_and_missing(self):
        m = self.epoch.copy()
        m[0, 2] = np.nan
        data, _ = replay(self.mask, m, self.epoch, self.truth, self.truth)
        r = self.rows(data)
        self.assertEqual(r[0]['missing'], 1)
        self.assertEqual(r[1]['defined'], 1)
        self.assertEqual(r[1]['common'], 0)
        self.mask[0, 0] = 1
        data, _ = replay(self.mask, m, self.epoch, self.truth, self.truth)
        self.assertTrue(np.isnan(data).all())
        self.assertEqual(self.rows(data)[0]['partial'], 1)
        self.mask[0, 0] = 16
        with self.assertRaises(ValueError):
            replay(self.mask, m, self.epoch, self.truth, self.truth)

    def test_singular_and_undefined_direction(self):
        a = np.broadcast_to([0., 1.], self.truth.shape)
        data, _ = replay(self.mask, a, self.epoch, self.truth, self.truth)
        r = self.rows(data)
        self.assertEqual(r[0]['rank_loss'], 1)
        self.assertIsNone(r[2]['error_median_m'])
        p = np.tile([[[1., 0.], [0., 1.], [-1., 0.], [0., -1.]]], (1, 3, 1))
        data, _ = replay(self.mask, p, p, p, p)
        self.assertEqual(self.rows(data)[0]['no_axis'], 1)
        self.assertEqual(self.rows(data)[0]['shared_rank'], 1)

    def test_public_summary(self):
        root = Path(__file__).resolve().parents[1]/'docs/metrics'
        def read(stem):
            with (root/('projection_vector'+stem+'.csv')).open(encoding='utf8') as f:
                return list(csv.DictReader(f))

        base = {(r['profile'], r['clock']): r for r in read('')
                if r['axis'] == 'control' and r['fit'] == 'encounters'}
        rows = read('_limits')
        self.assertEqual(len({(r['profile'], r['clock'], r['baseline'], r['stage']) for r in rows}), 40)
        for r in rows:
            prior = base[r['profile'], r['clock']]
            for k in ('histories', 'empty', 'partial', 'complete'):
                self.assertEqual(prior[k], r[k])
            self.assertEqual(sum(int(r[k]) for k in ('missing', 'rank_loss', 'defined')), int(r['complete']))
            self.assertEqual(sum(int(r[k]) for k in ('lower', 'tied', 'higher')), int(r['common']))
            self.assertEqual(int(r['common'])+int(r['no_axis']), int(r['shared_rank']))
            if r['stage'] == 'measured':
                self.assertEqual(r['defined'], prior['estimated'])
                if r['common'] == prior['estimated']:
                    for k in ('condition_median', 'condition_p90', 'error_median_m', 'error_p90_m'):
                        self.assertEqual(prior[k], r[k])
            if r['stage'] == 'noiseless' and int(r['common']):
                self.assertLessEqual(float(r['error_p90_m']), 1e-6)
