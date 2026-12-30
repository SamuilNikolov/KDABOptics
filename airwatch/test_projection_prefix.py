"""Spatial separation of simultaneous leaders and independent analytical totals."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_prefix import LABELS, OFFSETS, diagnose, inspect, overlap


def metric(stem):
    with (Path(__file__).resolve().parents[1]/'docs/metrics'/('projection_'+stem+'.csv')).open() as f:
        return list(csv.DictReader(f))


def example(key, dx):
    return dict(track=key, width_px=10., height_px=6., center_px=[dx, 0.], anchor_px=[dx, 0.])


class Prefix(unittest.TestCase):
    def test_overlap(self):
        a = (0., 0., 10., 6., 1., 2.)
        b = (0., 0., 5., 6., 4., 6.)
        self.assertEqual(overlap(a, b), (5., .5, .5))
        self.assertEqual(overlap(b, a), overlap(a, b))
        self.assertEqual(overlap(a, (10., 0., 10., 6., 0., 0.))[-1], 0.)
        with self.assertRaises(ValueError):
            overlap(a, (0., 0., -1., 6., 0., 0.))

    def test_qualifying(self):
        candidates = [example(i, dx) for i, dx in enumerate([8., 7., 13.])]
        frames = {s: candidates for s in range(60)}
        frames.update({s: [example(4, 0.)] for s in range(60, 120)})
        info = inspect(frames)
        self.assertEqual(info[0], {0, 1, 2})
        self.assertEqual(info[1], {0, 1, 2, 4})
        key, stats, tags = diagnose(*info, np.zeros((15, 2)))
        self.assertEqual(key, 'tied_one')
        self.assertEqual(tags[45, 0], (8., 0))
        self.assertEqual(stats['near'], 15)
        self.assertEqual(stats['identical'], 1)
        self.assertEqual(stats['retied'], 1)
        self.assertEqual(stats['persistent'], 0)
        self.assertEqual(stats['disjoint'], 0)
        self.assertEqual(diagnose(*info, np.ones((15, 2)))[0], 'tied_multiple')
        self.assertEqual(diagnose(*info, np.full((15, 2), 80.))[0], 'tied_zero')
        self.assertEqual(inspect({s: frames[s] for s in range(60)})[0], info[0])

    def test_absence(self):
        frames = {s: [example(0, 0.)] for s in range(15)}
        frames.update({s: [example(1, 0.)] for s in range(38, 53)})
        key, counts, _ = diagnose(*inspect(frames), np.zeros((15, 2)))
        self.assertEqual(key, 'tied_one')
        self.assertEqual(counts['union'], 30)
        self.assertEqual(counts['shared'], 0)
        self.assertEqual(counts['simultaneous'], 0)
        self.assertEqual(counts['near'], 8)
        frames[37] = frames.pop(52)
        self.assertEqual(diagnose(*inspect(frames), np.zeros((15, 2)))[0], 'tied_zero')
        frames[37] *= 2
        with self.assertRaises(ValueError):
            inspect(frames)

    def test_public(self):
        rows = metric('prefix')
        cells = {(v['profile'], v['category'], v['axis'], int(v['shift_m'])): v for v in rows}
        self.assertEqual(len(rows), len(cells))
        self.assertEqual(len(rows), 54)
        archive = metric('acquisition')
        previous = metric('wait')
        for p in ('guarded', 'bundled'):
            for axis, m in OFFSETS:
                def cell(group):
                    return cells[p, group, axis, m]
                for label in ('all', 'tied', 'accepted'):
                    parts = [cell(x) for x in LABELS if label == 'all' or x.startswith(label+'_')]
                    for field in ('recordings', 'scheduled', 'leaders', 'union', 'shared', 'simultaneous',
                                  'disjoint', 'qualifying', 'usable', 'unshifted', 'event'):
                        self.assertEqual(int(cell(label)[field]), sum(int(y[field]) for y in parts))
                for label, stage in [('all', 'planned'), ('accepted', 'selected')]:
                    ref = [r for r in archive if r['profile'] == p and r['axis'] == axis
                           and int(r['shift_m']) == m and r['stage'] == stage]
                    for x, y in (('usable', 'usable'), ('event', 'event'), ('unshifted', 'control')):
                        self.assertEqual(int(cell(label)[x]), sum(int(v[y]) for v in ref))
                r, = [v for v in previous if v['profile'] == p and v['sky'] == 'all'
                      and v['axis'] == axis and int(v['shift_m']) == m]
                self.assertEqual(r['ties'], cell('tied')['recordings'])
                self.assertEqual(r['initial_tracks'], cell('accepted')['recordings'])
                self.assertEqual(cell('tied')['identical'], r['ties'])
                self.assertEqual(cell('tied')['disjoint'], cell('tied')['union'])
                self.assertEqual(cell('accepted')['median_min_iou'], '')
