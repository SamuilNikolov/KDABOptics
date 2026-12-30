"""Candidate sets retain missing observations and distinguish mixed outcomes."""
import unittest

import numpy as np

from .projection_set import ARMS, consensus, intersect, summarize
from .test_projection_wait import load


class CandidateSet(unittest.TestCase):
    def test_independent_associations(self):
        slots = np.full((3, 1, 12), 72)
        slots[2, 0, 0] = 73
        slots[1, 0, 1] = -1
        slots[:, 0, 2:4] = -1
        reasons = np.where(slots == -1, 7, 0)
        reasons[:, :, 3] = 1
        a, b = intersect(slots, reasons)
        np.testing.assert_equal(a[0, :5], [-1, -1, -1, -1, 72])
        np.testing.assert_equal(b[0, :5], [10, 9, 7, 1, 0])
        reasons[1, 0, 1] = 0
        with self.assertRaises(ValueError):
            intersect(slots, reasons)

    def test_fixed_set(self):
        c = np.ones((3, len(ARMS), 2, 3), 'u1')
        c[:, :, 0] = [2, 0, 1]
        c[1, :, 1, 1] = 2
        expected = np.tile([[2, 0, 1], [1, 3, 1]], (len(ARMS), 1, 1))
        np.testing.assert_equal(consensus(c), expected)
        np.testing.assert_equal(consensus(c[::-1]), expected)
        c[1, 0, 1, 1] = 0
        with self.assertRaises(ValueError):
            consensus(c)

    def test_different_starting_state(self):
        x = np.ones((2, len(ARMS), 1, 3), 'u1')
        x[0, 0] = [2, 1, 1]
        x[0, 1] = [2, 2, 2]
        joint = x.copy()
        joint[0, 0] = [3, 1, 3]
        joint[0, 1] = [2, 2, 3]
        base = x.copy()
        base[0] = 0
        mask = np.full((2, 1, 3), 15, 'u1')
        def compute():
            return list(summarize('test', 'all', base, x, x, joint, mask, mask,
                                  np.array([True, False]), np.arange(2), np.arange(2), {}))
        r = compute()[1]
        self.assertEqual((r['matched_event'], r['set_event'], r['shared']), (2, 2, 1))
        self.assertEqual((r['set_gain'], r['set_loss'], r['from_quiet'], r['from_mixed']), (1, 1, 1, 1))
        joint[1, 0, 0, 0] = 3
        with self.assertRaises(ValueError):
            compute()

    def test_public(self):
        data = load('set')
        def key(r):
            return tuple(r[k] for k in ('profile', 'sky', 'axis', 'shift_m'))
        previous = {key(v): v for v in load('tie_motion') if v['rule'] == 'margin'}
        self.assertEqual(len(data), 60)
        self.assertEqual(set(map(key, data)), set(previous))
        for r in data:
            def n(k):
                return int(r[k])
            for x, y in (('original_event', 'original_event'), ('motion_event', 'extra_event'),
                         ('motion_usable', 'extra'), ('original_usable', 'original_usable'), ('ties', 'ties')):
                self.assertEqual(r[x], previous[key(r)][y])
            self.assertEqual(n('common_reports')+n('missing_other')+n('different_exposure'), n('matched_by_winner'))
            self.assertEqual(n('motion_usable')-n('dropped'), n('common_usable'))
            self.assertEqual(n('control_quiet')+n('control_warn')+n('control_mixed'), n('common_usable'))
            self.assertEqual(n('all_quiet')+n('all_warn')+n('mixed'), n('common_usable'))
            self.assertEqual(n('motion_event')-n('dropped_event')-n('mask_loss')+n('mask_gain'), n('matched_event'))
            self.assertEqual(n('matched_event'), n('shared')+n('set_loss'))
            self.assertEqual(n('set_event'), n('shared')+n('set_gain'))
            self.assertEqual(n('total_event'), n('original_event')+n('set_event'))
            self.assertEqual(n('control_quiet'), 0)
            if n('shift_m'):
                self.assertEqual(n('set_event'), n('from_mixed'))
            if r['sky'] == 'all' and r['axis'] == 'along' and n('shift_m') == 25:
                expected = (3490, 935, 416, 527, 737) if r['profile'] == 'guarded' else (962, 398, 266, 158, 208)
                self.assertEqual((n('common_usable'), n('matched_control'), n('control_warn'),
                                  n('matched_event'), n('set_event')), expected)
