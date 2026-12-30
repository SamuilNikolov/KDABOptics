import unittest

import numpy as np

from .projection_onset import ARMS, STATUS, decide, rolling, scenarios, summarize
from .report_projection import inject
from .test_report_projection import pinhole


class ProjectionOnset(unittest.TestCase):
    def setUp(self):
        self.report = np.tile([3000., 0., 0.], (1, 12, 1))
        self.base = inject(self.report, np.tile([1., 0.], (1, 12, 1)))
        self.times = np.arange(2.4, 14., 1.)[None, :]
        self.lens = pinhole()
        self.xy = np.tile(self.lens.center, (1, 12, 1))
        self.code = np.zeros((1, 12), 'u1')

    def test_signed_ramp_follows_measurement_time(self):
        reports, amount = scenarios(self.base, self.times)
        self.assertEqual(len(set(ARMS)), 17)
        np.testing.assert_array_equal(amount[..., :4], 0.)
        j = ARMS.index(('ramp', 'right', -60))
        np.testing.assert_allclose(amount[j, 0, 4:], [-4., -14., -24., -34., -44., -54., -60., -60.])
        np.testing.assert_allclose(reports[j, 0, :, 1], -amount[j, 0])
        k = ARMS.index(('step', 'along', 25))
        np.testing.assert_array_equal(reports[k, 0, 4:, 0], 3025.)
        np.testing.assert_array_equal(self.base[0], self.report)

    def test_bad_timeline(self):
        for slot, val in [(3, 6.), (4, 5.), (9, 12.1), (10, np.nan)]:
            times = self.times.copy()
            times[0, slot] = val
            with self.assertRaises(ValueError):
                scenarios(self.base, times)

    def test_freshness_and_causal_prefix(self):
        reports, _ = scenarios(self.base, self.times)
        self.code[:, [3, 5]] = 1
        self.xy[:, [3, 5]] = np.nan
        scores, mask, _ = rolling(self.lens, reports, self.xy, self.code)
        j = ARMS.index(('step', 'right', 60))
        self.assertEqual(mask[j, 0, :3].tolist(), [7, 11, 5])
        np.testing.assert_allclose(scores[j, 0, :3], [0., 20./3., np.nan])
        reports[:, :, 6:] = [-1., 0., 0.]
        after, dropped, outside = rolling(self.lens, reports, self.xy, self.code)
        np.testing.assert_array_equal(scores[..., :3], after[..., :3])
        self.assertTrue(outside[..., 6:].all())
        self.assertTrue(np.isnan(after[..., 3:]).all())
        self.assertEqual(dropped[j, 0, -1], 0)
        for series, masks in [(scores, mask), (after, dropped)]:
            status, first, _ = decide(series, masks, 5.)
            self.assertEqual((STATUS[status[j, 0]], first[j, 0]), ('incremental', 1))

    def test_first_alert_never_replaced(self):
        score = np.zeros((2, 8, 9))
        score[:, 0, 0] = np.nan
        score[:, 1, 0] = 5.
        score[:, 2, 1:] = np.nan
        score[:, 3, 6:] = np.nan
        score[0, 4, 1] = 7.
        score[0, 7, 2] = 7.
        score[0, 6, 3] = 7.
        score[1, 4:, 2:4] = 5.
        mask = np.full(score.shape, 15, 'u1')
        mask[1, [4, 5], 2] = 11
        status, first, last = decide(score, mask, 5.)
        self.assertEqual(status[1].tolist(), [0, 1, 2, 3, 4, 5, 6, 4])
        self.assertEqual(first[1].tolist(), [0, 0, 0, 0, 2, 2, 2, 2])
        self.assertEqual(last[1].tolist(), [8, 8, 0, 5, 8, 8, 8, 8])
        self.assertFalse((status[0] == 6).any())
        score[1, 0, 0] = 0.
        with self.assertRaises(ValueError):
            decide(score, mask, 5.)

    def test_denominators_censoring_and_equal_weights(self):
        status = np.array([0, 1, 2, 3, 4, 5, 6, 6])
        first = np.array([0, 0, 0, 0, 2, 2, 2, 8])
        last = np.array([8, 8, 0, 4, 8, 8, 8, 8])
        group = np.array([0]*6+[1]*2)
        out = summarize(status, first, last, np.arange(-8., 0.), group)
        self.assertEqual(sum(out[k] for k in STATUS), 8)
        self.assertEqual((out['quiet'], out['followed'], out['followed_to_end']), (6, 5, 4))
        self.assertEqual((out['warned_2s'], out['incremental_2s']), (3, 1))
        self.assertEqual((out['balanced_2s'], out['balanced_8s']), (.25, .5))
        self.assertEqual((out['incremental_median_s'], out['incremental_median_abs_m']), (5., 1.5))
        last[-1] = 7
        with self.assertRaises(ValueError):
            summarize(status, first, last, np.arange(-8., 0.), group)
