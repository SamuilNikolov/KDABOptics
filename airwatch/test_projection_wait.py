"""An acquisition delay must never provide evidence for an earlier requested time."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_wait import ARMS, LOCK, WAIT, Lock, associate, extend, observations, proximity, summarize


def load(name):
    with (Path(__file__).resolve().parents[1]/'docs/metrics'/('projection_'+name+'.csv')).open() as f:
        return list(csv.DictReader(f))


class Wait(unittest.TestCase):
    def test_tie(self):
        frames = {i: [dict(track=11), dict(track=12)] for i in range(30)}
        frames.update({i: [dict(track=11)] for i in range(65, WAIT)})
        frames.update({i: [dict(track=12, anchor_px=[3., 1.], width_px=2.)] for i in range(WAIT, 480)})
        first, final, start = extend(frames)
        self.assertEqual((first.status, final.track, start), ('ambiguous', 11, WAIT))
        self.assertEqual(observations(frames, final, start), {})
        frames[67].append(dict(track=11))
        with self.assertRaises(ValueError):
            extend(frames)

    def test_unchanged(self):
        for n in (0, 10, 15, 33):
            frames = {i: [dict(track=2)] for i in range(n)}
            frames.update({i: [dict(track=3)] for i in range(LOCK, WAIT)})
            first, final, start = extend(frames)
            self.assertEqual(first, final)
            self.assertEqual(start, LOCK)
        frames = {i: [dict(track=1), dict(track=2)] for i in range(28)}
        frames[119] = [dict(track=1)]
        self.assertEqual(extend(frames)[1].status, 'short')
        frames[118] = [dict(track=1)]
        self.assertEqual(extend(frames)[1].track, 1)
        frames[119].append(dict(track=2))
        frames[118].append(dict(track=2))
        self.assertEqual(extend(frames)[1].status, 'ambiguous')

    def test_time_and_loss(self):
        lock = Lock(1, 'used', 41, 40)
        ages = np.full((4, 12), .5)
        ages[:, 2] = [1.01, 1., 1.01, np.nan]
        kept = np.ones(ages.shape, bool)
        kept[2, 2] = False
        times, code, xy = associate(lock, WAIT, {120: (5., 8., 7.)}, ages, kept)
        np.testing.assert_equal(code[:, 2], [6, 0, 1, 2])
        np.testing.assert_equal(times[:, 2], [-1, 120, -1, -1])
        np.testing.assert_equal(xy[1, 2], [5., 8.])
        with self.assertRaises(ValueError):
            associate(lock, WAIT, {119: (5., 8., 7.)}, ages, kept)

    def test_distinct_anchors(self):
        times = np.array([[120, 150, 179, 210, 241, -1, -1, -1, -1, -1, -1, -1]]*2)
        tags = np.where(times < 0, 0, np.where(times == 120, 1, 2))
        flags, *counts = proximity(np.array([[3, 1, 0]]*2, 'u1'), times, tags)
        np.testing.assert_equal(flags, [[True, False, False]]*2)
        self.assertEqual(counts, [4, 2, 2, 1])

    def test_reject_changed_support(self):
        before = np.ones((2, len(ARMS), 1, 3), 'u1')
        after = before.copy()
        after[0, 0] = 2
        g = np.arange(2)
        with self.assertRaises(ValueError):
            list(summarize('test', 'all', before, after, before, np.zeros_like(before[:, 0], bool), g, g, {}))

    def test_public(self):
        rows = load('wait')
        sky = load('sky')
        self.assertEqual(len(rows), 60)
        keys = ('profile', 'axis', 'shift_m')
        for r in rows:
            same = lambda v: all(v[k] == r[k] for k in keys)
            sources = [v for v in sky if same(v) and r['sky'] in ('all', v['sky'])]
            self.assertEqual(len(sources), 5 if r['sky'] == 'all' else 1)
            for x, y in (('original_usable', 'usable'), ('original_event', 'event'),
                         ('initial_tracks', 'prefix_used'), ('ties', 'prefix_ambiguous')):
                self.assertEqual(int(r[x]), sum(int(v[y]) for v in sources))
            def n(k):
                return int(r[k])
            self.assertEqual(n('usable')-n('original_usable'), n('extra'))
            self.assertEqual(n('extra_control')+n('extra_quiet'), n('extra'))
            self.assertEqual(n('extra_first')+n('extra_second')+n('extra_third'), n('extra'))
            self.assertEqual(n('event')-n('original_event'), n('extra_event'))
            self.assertLessEqual(n('flagged_event'), n('extra_event'))
            self.assertLessEqual(n('common_event'), min(n('extra_event'), n('analytical_on_extra')))
            self.assertLessEqual(n('extra_complete_event'), n('extra_complete_eligible'))
            if r['sky'] == 'all':
                for field in ('extra', 'extra_distinct', 'extra_control', 'extra_event', 'flagged', 'recovered'):
                    self.assertEqual(n(field), sum(int(v[field]) for v in rows if same(v) and v['sky'] != 'all'))
                if r['profile'] == 'guarded':
                    self.assertEqual((n('ties'), n('recovered'), n('extra')), (15, 0, 0))
                else:
                    self.assertEqual((n('ties'), n('recovered'), n('extra')), (5, 2, 513))
                    self.assertEqual((n('extra_control'), n('flagged_control')), (323, 256))
