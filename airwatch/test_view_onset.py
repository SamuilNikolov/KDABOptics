"""Paired first warnings on the ten exact-position flight paths."""
from pathlib import Path
import unittest

import numpy as np

from .view_onset import ARMS, by_time, calculate, check, comparison, transient
from .view_geometry import CASES, DRAWS, RECEIPTS, geometry, noise, SEED_OFFSET, trial


class ViewOnset(unittest.TestCase):
    def test_epoch_and_shape(self):
        path, _ = geometry(0)
        draws = noise(SEED_OFFSET)
        x, _ = trial(path, draws, 'nominal')
        t = RECEIPTS-.5-draws.jitter
        reports, amount = transient(x, t)
        for j, (kind, axis, m) in enumerate(ARMS):
            target = x[CASES.index((axis, m))]
            np.testing.assert_array_equal(reports[j, :, :4], x[0, :, :4])
            np.testing.assert_allclose(reports[j, :, -2:], target[:, -2:], rtol=0., atol=1e-10)
            fraction = (t[:, 4]-6.)/6. if kind == 'ramp' else np.ones(DRAWS)
            np.testing.assert_allclose(amount[j, :, 4], m*fraction)
        t[2, 4] = 5.9
        with self.assertRaises(ValueError):
            transient(x, t)

    def test_first_and_common_baseline(self):
        state = np.array([[[6, 6, 0], [1, 6, 6]], [[4, 3, 5], [6, 3, 4]]])
        time = np.array([[[4, 5, 0], [0, 4, 2]], [[2, 0, 1], [1, 0, 2]]])
        hit, base = by_time(state, time, 4)
        row = comparison(hit, base, [0, 1])
        self.assertEqual(row['scheduled'], 6)
        self.assertEqual(row['common'], 4)
        self.assertEqual(row['near_only'], 1)
        self.assertEqual(row['oblique_only'], 3)
        self.assertEqual(row['common_oblique'], 2)
        hit, _ = by_time(state, time, 8)
        self.assertEqual(comparison(hit, base, [0, 1])['both_new'], 1)
        state[:, 0] = 0
        time[:, 0] = 0
        self.assertIsNone(comparison(*by_time(state, time, 8), [0, 1])['common_difference_pp'])
        with self.assertRaises(ValueError):
            by_time(state, time, 9)
        time[0, 0, 0] = 1
        with self.assertRaises(ValueError):
            by_time(state, time, 4)

    def test_reproduce_and_reconcile(self):
        result, data = calculate()
        check(Path(__file__).resolve().parents[1]/'docs/metrics', result)
        self.assertEqual([len(x) for x in result.values()], [90, 80, 32])
        for r in result['view_onset.csv']:
            self.assertEqual(r['scheduled'], r['no_baseline']+r['already_warning']+r['quiet'])
            self.assertEqual(r['warned'], r['control_warning']+r['changed_mask']+r['incremental'])
            self.assertEqual(r['warned'], r['warned_8s'])
            self.assertEqual(r['incremental'], r['incremental_8s'])
            self.assertLessEqual(r['incremental_4s'], r['incremental_8s'])
            if r['axis'] == 'control':
                self.assertEqual(r['incremental'], 0)
        for r in result['view_onset_lag.csv']:
            self.assertEqual(r['nominal']+r['gained'], r['delayed']+r['lost'])
        for r in result['view_onset_contrast.csv']:
            self.assertEqual(r['flights'], r['improved']+r['tied']+r['worsened'])
        # No missed packet can trigger a follow-up, including the eighth second.
        usable = np.isfinite(data['scores'][..., 1:])
        self.assertFalse((usable & ~data['kept'][:, :, None, None, :, 4:]).any())
        self.assertTrue(np.array_equal(np.isnan(data['trigger_m']), data['first_s'] == 0))
