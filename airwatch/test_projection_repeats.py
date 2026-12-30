"""Paired repeat statistics are conditional on fixed recordings and reference clocks."""
import unittest

import numpy as np

from .projection_repeats import DRAWS, MEASURES, REPEATS, counts, schedules, spread, summarize
from .test_projection_wait import load


class Repeats(unittest.TestCase):
    def test_seed_ranges(self):
        all_seeds = []
        for g in range(1, 10):
            seeds, signals = schedules(g)
            all_seeds.extend(seeds)
            self.assertEqual(seeds[0], 496901+g)
            self.assertEqual(seeds[-1], 596901+10*REPEATS+g)
            self.assertEqual(signals.jitter.shape, ((1+REPEATS)*DRAWS, 12))
        self.assertEqual(len(set(all_seeds)), 585)
        with self.assertRaises(ValueError):
            schedules(10)

    def test_event_rules(self):
        codes = np.ones((3, DRAWS*(REPEATS+1), 3), 'u1')
        masks = np.full_like(codes, 15)
        status = np.full(codes.shape[:2], 3, 'u1')
        first = np.zeros_like(status)
        codes[0, 0, 0] = 2
        codes[1, :3, 1] = 2
        masks[1, 1, 1] = 14
        status[1, :3] = [4, 6, 6]
        first[1, :3] = [1, 4, 5]
        table = counts(codes, masks, status, first)
        self.assertEqual(list(table[:, 1, 0]), [287, 2, 95, 1, 96, 1, 2])
        self.assertEqual(list(table[:, 0, 0]), [288, 1, 96, 1, 96, 0, 0])
        self.assertEqual(list(table[:, 1, 1]), [288, 0, 96, 0, 96, 0, 0])

    def test_contrasts(self):
        x = np.zeros((2, 55, len(MEASURES), 3, REPEATS+1), int)
        x[:, :, 1, 1:] = np.arange(REPEATS+1)
        x[1, :, 1, 2] += 3
        x[0, :, 1, 1, 0] += 20
        tab = {(r['endpoint'], r['axis'], r['clock'], r['scale']): r
               for r in summarize(x, np.arange(55) % 9)}
        r = tab['window_event', 'right_minus_along', 'late_minus_shared', 'count']
        self.assertEqual((r['original'], r['average'], r['sd']), (23*55, 3*55, 0.))
        y = spread(np.r_[999, [0, 2]*32])
        self.assertAlmostEqual(y['sd'], np.sqrt(64/63))
        self.assertAlmostEqual(y['mcse'], np.sqrt(1/63))
        with self.assertRaises(ValueError):
            spread(np.zeros(64))

    def test_public(self):
        rows = load('repeats')
        table = {(r['endpoint'], r['axis'], r['clock'], r['scale']): r for r in rows}
        self.assertEqual((len(rows), len(table)), (225, 225))
        for (e, a, c, u), r in table.items():
            def n(key):
                return float(r[key])
            self.assertEqual(n('repeats'), 64)
            self.assertLessEqual(n('low'), n('average'))
            self.assertLessEqual(n('average'), n('high'))
            self.assertAlmostEqual(n('sd')/8, n('mcse'))
            for field in ('original', 'average'):
                if c == 'late_minus_shared':
                    self.assertAlmostEqual(n(field), float(table[e, a, 'late100', u][field])
                                           - float(table[e, a, 'shared', u][field]))
                if a == 'right_minus_along':
                    self.assertAlmostEqual(n(field), float(table[e, 'right', c, u][field])
                                           - float(table[e, 'along', c, u][field]))
        for row in load('onset'):
            if (row['profile'] != 'guarded' or row['clock'] not in ('shared', 'late100')
                    or row['shape'] not in ('step', 'control') or row['rule'] != 'fixed'
                    or row['shift_m'] not in ('0', '25')):
                continue
            field = 'warned' if row['shape'] == 'control' else 'incremental'
            for h in (4, 8):
                r = table[f'first_{h}s', row['axis'], row['clock'], 'count']
                self.assertEqual(float(r['original']), int(row[f'{field}_{h}s']))
        r = table['window_event', 'right_minus_along', 'shared', 'count']
        self.assertEqual(float(r['original']), 10346-920)
