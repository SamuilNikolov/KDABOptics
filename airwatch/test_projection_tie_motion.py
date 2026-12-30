"""Only the common optical prefix may resolve a tie."""
import unittest

import numpy as np

from .projection_tie_motion import resolve
from .test_projection_wait import load


def pair(distance, n=20):
    return {i: [dict(track=11, anchor_px=[-5., 8.]),
                dict(track=12, anchor_px=[55.+(distance if i >= n-5 else 0.), -9.])]
            for i in range(n)}


class Motion(unittest.TestCase):
    def test_strict_and_margin(self):
        for d, key, best in [(0., None, None), (.49, None, 12), (.5, 12, 12), (-.6, 12, 12)]:
            v = pair(d)
            v[60] = [dict(track=11, anchor_px=[999., -80.])]
            a = resolve(v, 500.)
            self.assertEqual((a.margin.track, a.maximum.track), (key, best))
            self.assertEqual(a.original.status, 'ambiguous')
            self.assertAlmostEqual(a.scores[12], abs(d)*2.)
            for items in v.values():
                items.reverse()
            self.assertEqual(a, resolve(v, 500.))

    def test_median_points_and_third_candidate(self):
        v = pair(3.)
        for t, items in v.items():
            items.append(dict(track=13, anchor_px=[0., 4.*t]))
        v[0][0]['anchor_px'] = [-400., 800.]
        a = resolve(v, 1000.)
        self.assertEqual(a.scores, {11: 0., 12: 3., 13: 60.})
        self.assertEqual(a.margin.track, 13)
        v[0][0]['anchor_px'] = [np.nan, 0.]
        with self.assertRaises(ValueError):
            resolve(v, 1.)

    def test_shared_slots(self):
        v = pair(3., 16)
        for t in (0, 1):
            v[21+t] = [v[t].pop()]
        a = resolve(v, 1200.)
        self.assertEqual(a.shared, tuple(range(2, 16)))
        self.assertEqual(a.scores, {})
        self.assertEqual(a.maximum.status, 'ambiguous')
        self.assertEqual(a.margin, a.original)
        v[1].extend(v.pop(22))
        self.assertEqual(resolve(v, 1200.).margin.track, 12)

    def test_other_starts_and_invalid_inputs(self):
        for n in (0, 10, 15, 60):
            a = resolve({i: [dict(track=3)] for i in range(n)}, 700.)
            self.assertEqual(a.maximum, a.original)
            self.assertEqual(a.margin, a.original)
            self.assertFalse(a.scores)
        with self.assertRaises(ValueError):
            resolve({}, 0.)
        v = pair(20.)
        v[4].append(dict(track=11))
        with self.assertRaises(ValueError):
            resolve(v, 10.)

    def test_public(self):
        data = load('tie_motion')
        keys = ('profile', 'sky', 'axis', 'shift_m')
        def key(r):
            return tuple(r[k] for k in keys)
        base = {key(v): v for v in load('wait')}
        self.assertEqual(len(data), 120)
        self.assertEqual(len({(r['rule'], key(r)) for r in data}), 120)
        for r in data:
            self.assertEqual(r, dict(next(v for v in data if key(v) == key(r) and v['rule'] != r['rule']),
                                     rule=r['rule']))
            for k in ('initial_tracks', 'ties', 'original_usable', 'original_event'):
                self.assertEqual(r[k], base[key(r)][k])
            def n(k):
                return int(r[k])
            self.assertEqual(n('ties'), n('recovered'))
            self.assertEqual(n('recovered'), n('prefix_near')+n('prefix_far')+n('prefix_absent'))
            self.assertEqual(n('flagged_control'), n('flagged'))
            self.assertEqual(n('usable')-n('original_usable'), n('extra'))
            self.assertEqual(n('event')-n('original_event'), n('extra_event'))
            self.assertEqual(n('extra_control')+n('extra_quiet'), n('extra'))
            if r['sky'] == 'all' and r['axis'] == 'along' and r['shift_m'] == '25':
                expected = (3772, 941, 652, 533, 11) if r['profile'] == 'guarded' else (1176, 469, 326, 222, 3)
                self.assertEqual((n('extra'), n('extra_control'), n('flagged'), n('extra_event'),
                                  n('prefix_near')), expected)
