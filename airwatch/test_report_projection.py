import unittest

import numpy as np

from optics import lens_from_record
from .report_projection import (CASES, CODES, Lock, distances, evaluate, inject, match, select)


def pinhole():
    return lens_from_record(dict(edge=1280, cameras={'cam0': dict(
        enu=[0., 0., 0.], forward=[1., 0., 0.], right=[0., -1., 0.], up=[0., 0., 1.],
        cx=639.5, cy=639.5, k=[0.]*4, height=720, fov=10., projection=1,
        fit=1, f_px=7300.)}), 0, True)


class ReportProjection(unittest.TestCase):
    def test_strict_prefix_and_ties(self):
        rows = {s: [dict(track=5)] for s in range(14)}
        self.assertEqual(select(rows).status, 'short')
        rows[60] = [dict(track=5)]
        self.assertIsNone(select(rows).track)
        rows[14] = [dict(track=5)]
        self.assertEqual(select(rows).track, 5)
        for i in range(15, 30):
            rows[i] = [dict(track=8)]
        self.assertEqual(select(rows).status, 'ambiguous')
        rows[1] *= 2
        with self.assertRaises(ValueError):
            select(rows)

    def test_no_future_or_expired_sample(self):
        age = np.zeros((1, 12))
        age[0, 0] = .45
        age[0, 4] = np.nan
        age[0, 5] = 6.1
        kept = np.ones_like(age, bool)
        kept[0, 3] = False
        index, code = match(Lock(3, 'used', 15, 0), np.array([76, 77, 121, 148, 180]), age, kept)
        self.assertEqual(index[0, :4].tolist(), [0, -1, -1, -1])
        self.assertEqual([CODES[x] for x in code[0, :6]],
                         ['used', 'no_match', 'no_match', 'lost_report', 'no_clock', 'before_lock'])
        with self.assertRaises(ValueError):
            match(Lock(3, 'used', 15, 0), np.array([59]), age, kept)

    def test_right_turn_and_no_mutation(self):
        states = np.array([[1., 2., 3.], [4., 5., 6.]])
        heading = np.array([[1., 0.], [0., 1.]])
        x = inject(states, heading)
        np.testing.assert_array_equal(x[CASES.index(('right', 5))], [[1., -3., 3.], [9., 5., 6.]])
        np.testing.assert_array_equal(x[CASES.index(('along', -5))], [[-4., 2., 3.], [4., 0., 6.]])
        np.testing.assert_array_equal(x[0], states)
        self.assertEqual(len(set(CASES)), 33)

    def test_radial_shift_and_one_observation(self):
        lens = pinhole()
        report = np.tile([3000., 0., 0.], (1, 12, 1))
        x = inject(report, np.tile([1., 0.], (1, 12, 1)))
        seen = np.tile(lens.center, (1, 12, 1))
        code = np.zeros((1, 12), 'u1')
        code[0, 4:7] = 1
        x[:, 0, 10] = [-10., 0., 0.]
        w, mask, uv, inside = evaluate(lens, x, seen, code)
        self.assertEqual(mask[0, 0].tolist(), [15, 8, 11])
        self.assertTrue(np.isnan(w[:, :, 1]).all())
        np.testing.assert_allclose(w[CASES.index(('along', 100)), 0, 0], [0., 0.])
        j = CASES.index(('right', 25))
        np.testing.assert_allclose(w[j, 0, 0], [25./3., 0.])
        d = distances(lens, uv[j], seen, inside[j] & (code == 0))
        self.assertAlmostEqual(d[0, 0, 0], 7300./120.)
        self.assertAlmostEqual(d[0, 0, 1], 1000.*np.arctan(1./120.), places=6)
        self.assertTrue(np.isnan(d[0, 10]).all())
