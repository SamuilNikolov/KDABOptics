"""First shifted warnings cannot be rescued by later time choices."""
import unittest

import numpy as np

from .projection_onset_interval import REASONS, assess, deadline
from .test_projection_wait import load


class OnsetInterval(unittest.TestCase):
    def test_deadline(self):
        status, first, update = np.array([[0, 1, 2, 3, 4, 5, 6, 6, 6],
                                          [0, 0, 0, 0, 4, 3, 2, 6, 8],
                                          [0, 0, 0, 1, 3, 1, 1, 3, 5]], 'u1')
        np.testing.assert_equal(deadline(status, first, update, 4, False), [0, 1, 2, 3, 4, 5, 6, 3, 2])
        np.testing.assert_equal(deadline(status, first, update, 8, False), status)
        self.assertEqual(deadline(status[:5], first[:5], update[:5], 4, True)[4], 6)
        with self.assertRaises(ValueError):
            deadline(status, first, update, 4, True)
        update[-1] = 0
        with self.assertRaises(ValueError):
            deadline(status, first, update, 4, False)

    def test_interior_and_span(self):
        s = np.full((1, 5, 3), 6, 'u1')
        f = np.full_like(s, 2)
        u = np.ones_like(s)
        s[0, 1, 0] = 4
        s[0, 3, 0] = 3
        f[0, 3, 0] = 0
        f[0, 3, 1] = 4
        f[0, :, 2] = [5, 3, 6, 5, 5]
        o, stable, lost = assess(s, f, u, 4, False, 2)
        self.assertEqual((o['lost_warning'], o['lost_control'], o['span_2s']), (1, 0, 1))
        self.assertEqual((o['moved'], o['three_false'], o['three_missed']), (1, 1, 1))
        np.testing.assert_equal(stable, [[False, True, False]])
        np.testing.assert_equal(lost, [[True, False, False]])

    def test_replay(self):
        def key(x):
            return tuple(x[k] for k in ('profile', 'clock', 'shape', 'axis', 'shift_m'))
        previous = {key(v): v for v in load('onset') if v['rule'] == 'fixed'}
        rows = load('onset_interval')
        tab = {(key(x), int(x['deadline_s']), int(x['start_ms'])): x for x in rows}
        self.assertEqual((len(rows), len(tab)), (80, 80))
        for (k, h, start), row in tab.items():
            ref = previous[k]
            def n(x):
                return int(row[x])
            field = 'warned' if k[-1] == '0' else 'incremental'
            self.assertEqual(n('scheduled'), 5280)
            self.assertEqual(n('quiet_zero'), int(ref['quiet']))
            self.assertEqual(n('raw_zero'), int(ref[f'warned_{h}s']))
            self.assertEqual(n('event_zero'), int(ref[f'{field}_{h}s']))
            if h == 8:
                self.assertEqual(n('follow_zero'), int(ref['followed']))
            self.assertEqual(n('event_all')+sum(n('lost_'+t) for t in REASONS), n('event_zero'))
            self.assertEqual(n('event_any'), n('event_zero')+n('gained'))
            self.assertEqual(n('event_all'), sum(n(f'span_{j}s') for j in range(h)))
            self.assertEqual(n('event_all'), n('moved')+n('span_0s'))
            for field in ('quiet', 'follow', 'raw', 'event'):
                self.assertLessEqual(n(field+'_all'), int(tab[k, h, -25][field+'_all']))
                self.assertGreaterEqual(n(field+'_any'), int(tab[k, h, -25][field+'_any']))
                for part in ('zero', 'all', 'any'):
                    self.assertLessEqual(n(field+'_'+part), int(tab[k, 8, start][field+'_'+part]))
