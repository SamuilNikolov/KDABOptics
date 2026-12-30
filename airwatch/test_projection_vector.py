"""Test constant-vector recovery and its dependence on changes of bearing."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_vector import evaluate, fit, summarize


class Vector(unittest.TestCase):
    def test_exact_and_ill_conditioned(self):
        a = np.array([[0., .3], [0., 1e-7], [.8, .8], [.8, .8+np.pi]])
        b = np.stack((np.sin(a), np.cos(a)), axis=-1)
        z = b[..., 1]*7.5+b[..., 0]*3
        raw = fit(b, z, np.ones_like(z, bool))
        np.testing.assert_allclose(raw[:2, :2], [[7.5, -3.]]*2, atol=1e-7)
        self.assertGreater(raw[1, 2]/raw[1, 3], 1e7)
        self.assertTrue(np.isnan(raw[2:, :2]).all())

    def test_complete_replays(self):
        # Within each block the bearing stays fixed. The complete sequence has rank two.
        b = np.repeat([[[1., 0.], [0., 1.], [1., 0.]]], 4, axis=1)
        z = b[..., 1]*5-b[..., 0]*4
        m = np.full((1, 3), 15, 'u1')
        offsets = np.full_like(b, [5., 4.])
        data = evaluate(b, z, m, offsets)
        self.assertTrue(np.isnan(data[0, :3, 0]).all())
        np.testing.assert_allclose(data[0, 3, :2], [5., 4.])
        np.testing.assert_allclose(data[0, 3, 4:], [5., 4., 0.])
        independent = evaluate(b, z, m, offsets*0)
        np.testing.assert_equal(independent[..., :4], data[..., :4])
        z[0, 3:] = np.nan
        m[:] = [7, 0, 0]
        self.assertTrue(np.isnan(evaluate(b, z, m, offsets)[0, 3]).all())
        m[0, 0] = 15
        with self.assertRaises(ValueError):
            evaluate(b, z, m, offsets)

    def test_pairing(self):
        b = np.tile([[[1., 0.], [0., 1.]]], (1, 6, 1))
        z = b[..., 1]*5
        m = np.full((1, 3), 15, 'u1')
        g = np.array([4])
        def record():
            data = evaluate(b, z, m, np.zeros_like(b))
            return m[None].copy(), data[None]
        control = record()
        z[0, 2] = np.nan
        m[0, 0] = 11
        rows = summarize('a', 'b', ('along', 25), record(), control, g, g)
        self.assertEqual([r['matched'] for r in rows], [2, 0])
        self.assertIsNone(rows[1]['difference_error_median_m'])
        z[:] = np.nan
        m[:] = 0
        rows = summarize('a', 'b', ('control', 0), record(), control, g, g)
        self.assertEqual(rows[1]['empty'], 1)
        self.assertIsNone(rows[0]['condition_median'])

    def test_public_counts(self):
        root = Path(__file__).resolve().parents[1]/'docs/metrics'
        def read(stem):
            with (root/('projection_'+stem+'.csv')).open(encoding='utf8') as f:
                return list(csv.DictReader(f))
        def key(r):
            return r['profile'], r['clock'], r['axis'], r['shift_m']
        panels = {key(r): r for r in read('encounter')}
        rows = read('vector')
        self.assertEqual(len({(*key(r), r['fit']) for r in rows}), 80)
        for r in rows:
            p = panels[key(r)]
            self.assertEqual([p[k] for k in ('scheduled', 'unobserved', 'incomplete', 'complete')],
                             [r[k] for k in ('histories', 'empty', 'partial', 'complete')])
            count = 3 if r['fit'] == 'blocks' else 1
            self.assertEqual(int(r['eligible']), int(p['complete'])*count)
            self.assertEqual(int(r['estimated'])+int(r['singular']), int(r['eligible']))
            self.assertLessEqual(int(r['pooled_better']), int(r['four_fits']))
            if count == 1:
                self.assertLessEqual(int(r['matched']), int(p['matched_full']))
            if r['shift_m'] == '0':
                self.assertFalse(r['correct_half'])
                self.assertEqual(r['matched'], r['estimated'])
            else:
                self.assertLessEqual(int(r['correct_half']), int(r['direction_defined']))
