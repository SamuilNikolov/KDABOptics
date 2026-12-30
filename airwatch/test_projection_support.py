import unittest

import numpy as np

from .projection_support import OUTSIDE, REASONS, USABLE, before_projection, partition, summarize
from .report_projection import Lock, match


class ProjectionSupport(unittest.TestCase):
    def setUp(self):
        self.lock = Lock(1, 'used', 21, 0)
        self.kept = np.ones((1, 12), bool)
        self.age = np.zeros_like(self.kept, float)
        self.chosen = np.array([90, 150])
        self.recorded = np.zeros(480, bool)
        self.recorded[[90, 120, 150, 181]] = True

    def initial(self):
        index, code = match(self.lock, self.chosen, self.age, self.kept)
        slots = np.full(index.shape, -1)
        slots[index >= 0] = self.chosen[index[index >= 0]]
        return before_projection(self.lock, self.recorded, self.chosen, self.age, self.kept, slots, code)

    def test_match_track_and_future_exposure(self):
        self.kept[0, 4] = False
        self.age[0, 5] = np.nan
        self.age[0, 6] = 8.
        names = [REASONS[j] for j in self.initial()[0, :7]]
        self.assertEqual(names, ['usable', 'no_track', 'usable', 'no_exposure',
                                 'lost_report', 'no_clock', 'before_lock'])
        self.recorded[90] = False
        with self.assertRaises(ValueError):
            self.initial()

    def test_ambiguous_before_packet_loss(self):
        self.kept[:] = False
        self.lock = Lock(None, 'ambiguous', 22, 22)
        self.chosen = np.array([], int)
        self.assertTrue((self.initial() == REASONS.index('ambiguous')).all())

    def test_first_stage_with_fewer_than_two_pairs(self):
        start = np.array([[3, 3, 3, 9, 3, 6, 7, 9, 9, 9, 9, 9]])
        outside = np.ones_like(start, bool)
        outside[:, [3, 7, 8]] = False
        reports, cause, mask = partition(start, outside)
        self.assertEqual(cause.tolist(), [[3, 7, OUTSIDE]])
        self.assertEqual(mask.tolist(), [[8, 8, 1]])
        self.assertEqual(reports[0, 0], 3)
        outside[0, 11] = False
        _, updated, new_mask = partition(start, outside)
        self.assertEqual((updated[0, 2], new_mask[0, 2]), (USABLE, 9))

    def test_support_transitions_and_changed_masks(self):
        now = np.array([[9, 9, 9, 8, 9], [3, 3, 3, 3, 3]])
        base = np.array([[9, 9, 8, 9, 9], [3, 3, 3, 3, 3]])
        mask = np.array([[7, 11, 3, 1, 3], [0]*5])
        ref = np.array([[7, 15, 1, 7, 3], [0]*5])
        previous = base == USABLE
        previous[0, 0] = False
        reports = np.repeat(now, 4, axis=1)
        out = summarize(reports, now, mask, now == USABLE, base, ref, previous, np.array([1, 2]))
        self.assertEqual((out['recovered'], out['lost'], out['changed_mask'], out['same_mask']), (1, 1, 1, 2))
        self.assertEqual((out['new_warnings'], out['continued'], out['changed_warnings'],
                          out['recovered_warnings'], out['lost_control_warnings']), (1, 1, 1, 1, 1))
        self.assertAlmostEqual(out['balanced_coverage'], .4)
        now[0, 3] = 3
        with self.assertRaises(ValueError):
            summarize(reports, now, mask, now == USABLE, base, ref, previous, np.array([1, 2]))
