import unittest

import numpy as np

from .third_bearing import DRAWS, GRID, check, classify, correction, evidence, noise, observe, unit


class ThirdBearing(unittest.TestCase):
    def test_ideal_depth_recovery_and_degenerate_case(self):
        a = np.zeros(3)
        c = np.array([0., 200., 0.])
        target = np.array([[2500., 0., 10.], [2800., 20., 0.]])
        state = target+unit(target)*np.array([[35.], [-20.]])
        d, axis, _ = correction(state, a, c, unit(target-c)[None])
        np.testing.assert_allclose(d[0], [-35., 20.])
        np.testing.assert_allclose(state+axis*d[0, :, None], target)
        self.assertTrue(np.isnan(correction(state, a, a, unit(target)[None])[0]).all())
        self.assertTrue(np.isnan(correction(state, a, c, -unit(target-c)[None])[0]).all())

    def test_simulated_time_and_noise(self):
        p = np.column_stack((1000.+50.*GRID, GRID, GRID*0.))
        c = np.array([100., 10., 0.])
        rays = observe(p, c, 10000., noise()[0], 0., .1)
        self.assertTrue(np.isnan(rays[:, 0]).all())
        np.testing.assert_allclose(rays[2, 1:], unit(p[:-1]-c))
        with self.assertRaises(ValueError):
            observe(p, c, 0., noise()[0], 1., 0.)

    def test_fails_closed_and_preserves_original(self):
        good = np.array([True, False, True, True, True, True])
        extra = good.copy()
        extra[0] = False
        delta = np.array([[12., -13., 0., np.nan]])
        seen = np.array([[True, True, False, True]])
        np.testing.assert_array_equal(classify(good, extra, delta, seen), [[0, 1, 5, 4, 2, 3]])

    def test_interpolation_requires_both_ticks(self):
        age = np.full((DRAWS, 12), .45)
        kept = np.ones_like(age, bool)
        kept[:, 3] = False
        radio = age, kept, np.ones((DRAWS, 12, 4)), np.ones((DRAWS, 12, 2))
        ev = evidence(np.zeros((len(GRID), 6)), radio)
        mask = np.full((DRAWS, len(GRID)), 5, 'u1')
        mask[:, 10] = 4
        mask[:, 21] = 2
        code, calls = check(ev, mask)
        self.assertEqual(code[0, :4].tolist(), [7, 7, 0, 1])
        self.assertEqual(calls['available'].sum(), 2*DRAWS)

    def test_refuse_backfilling_or_losing_locked_positions(self):
        from .third_bearing_study import additions
        base = np.full((len(GRID), 6), np.nan)
        base[6] = 2.
        changed = base.copy()
        changed[50] = 4.
        good, extra = additions(changed, base, 195)
        self.assertEqual(int(extra.sum()), 1)
        self.assertEqual(int(good.sum()), 2)
        for change in (None, 198):
            with self.assertRaises(ValueError):
                additions(changed, base, change)
        changed[6] = 3.
        with self.assertRaises(ValueError):
            additions(changed, base, 195)

    def test_empty_recovery_is_not_evidence(self):
        from .third_bearing_study import count, OUTCOMES
        empty = np.zeros(len(GRID), bool)
        state = classify(empty, empty, np.empty((DRAWS, 0)), np.empty((DRAWS, 0), bool))
        calls = {k: np.zeros(3*DRAWS, bool) for k in OUTCOMES}
        result = count(state, empty, np.array([]), calls, calls)
        self.assertEqual(result['available'], 0)
        self.assertIsNone(result['retained_mae_m'])
        self.assertEqual(result['passed'], 0)
