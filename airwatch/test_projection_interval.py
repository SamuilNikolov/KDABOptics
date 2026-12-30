"""One time offset per replay. Keep the order of the quantifiers explicit."""
import unittest

import numpy as np

from .projection_interval import ARMS, WIDE, codes, flags, indices, outcomes
from .test_projection_wait import load


class Interval(unittest.TestCase):
    def test_endpoints_miss_a_change(self):
        support = np.ones((2, 5), bool)
        hit = np.array([[1, 0], [1, 0], [0, 1], [1, 0], [1, 0]], bool).T
        out = flags(support, support, hit, hit.all(1), 3)
        np.testing.assert_equal(out['three_false'], [True, False])
        np.testing.assert_equal(out['three_missed'], [False, True])
        self.assertFalse(out['persistent'].any())

    def test_nearest_and_validation(self):
        age = np.full((1, 12), .5)
        kept = np.ones((1, 12), bool)
        kept[:, 1] = False
        # Original request at frame 75. Tie at -1/60 s. At -125 ms no frame is close.
        slots = np.array([74, 75, 105])
        j = indices(slots, age, kept)
        self.assertEqual(j[WIDE.index(-4), 0, 0], 0)
        self.assertEqual(j[WIDE.index(-3), 0, 0], 1)
        self.assertEqual(j[0, 0, 0], -1)
        self.assertTrue((j[:, 0, 1] == -1).all())
        age[:, 2] += .001
        with self.assertRaises(ValueError):
            indices(slots, age, kept)

    def test_warning_changes_window(self):
        calls = np.ones((1, 3, len(ARMS), 1, 3), 'u1')
        for t in range(3):
            calls[0, t, 1, 0, t] = 2
        mask = np.full_like(calls, 3)
        window, enc = outcomes(calls, mask, 1)
        self.assertFalse(flags(*window, 1)['persistent'].any())
        self.assertTrue(flags(*enc, 1)['moving_window'].all())
        calls[0, 0, 0, 0, 2] = 2
        enc = outcomes(calls, mask, 1)[1]
        self.assertTrue(flags(*enc, 1)['lost_control'].all())
        mask[0, 2, 1, 0, 0] = 6
        enc = outcomes(calls, mask, 1)[1]
        self.assertTrue(flags(*enc, 1)['lost_support'].all())
        self.assertFalse(flags(*enc, 1)['lost_control'].any())

    def test_scores(self):
        mask = np.full((len(WIDE), len(ARMS), 1, 3), 7, 'u1')
        delta = np.zeros((*mask.shape, 2))
        delta[..., 0, :] = [3., 4.]
        self.assertTrue((codes(delta, mask)[..., 0] == 2).all())
        mask[..., 1] = 1
        with self.assertRaises(ValueError):
            codes(delta, mask)
        delta[..., 1, :] = np.nan
        self.assertTrue((codes(delta, mask)[..., 1] == 0).all())

    def test_public(self):
        def key(v):
            return tuple(v[k] for k in ('profile', 'clock', 'axis', 'shift_m'))
        first = {key(v): v for v in load('retiming')}
        enc = {key(v): v for v in load('encounter')}
        rows = load('interval')
        tab = {(key(v), v['unit'], int(v['start_ms'])): v for v in rows}
        self.assertEqual((len(rows), len(tab)), (80, 80))
        for (k, unit, start), r in tab.items():
            def n(x):
                return int(r[x])
            self.assertEqual(n('nominal'), sum(n(x) for x in ('persistent', 'lost_support', 'lost_control',
                                                               'lost_warning')))
            self.assertEqual(n('persistent'), n('same_window')+n('moving_window'))
            self.assertEqual(n('possible'), n('gained')+n('nominal'))
            self.assertEqual(n('persistent')+n('three_false'), n('three_all'))
            self.assertEqual(n('possible')-n('three_missed'), n('three_any'))
            self.assertGreaterEqual(n('endpoints_false'), n('three_false'))
            self.assertGreaterEqual(n('endpoints_missed'), n('three_missed'))
            ref = tab[k, unit, -25]
            self.assertLessEqual(n('persistent'), int(ref['persistent']))
            self.assertGreaterEqual(n('possible'), int(ref['possible']))
            if unit == 'window':
                self.assertEqual(r['nominal'], first[k]['at_zero'])
                for a, b in [('persistent', 'all_offsets'), ('possible', 'any_offset'),
                             ('supported_all', 'supported_all')]:
                    self.assertEqual(ref[a], first[k][b])
            else:
                self.assertEqual(r['nominal'], enc[k]['full_new' if int(k[3]) else 'complete_warning'])
        row = tab[('guarded', 'shared', 'along', '25'), 'encounter', -125]
        self.assertEqual([int(row[k]) for k in ('nominal', 'persistent', 'possible',
                                                'three_false', 'three_missed')], [498, 408, 700, 2, 1])
