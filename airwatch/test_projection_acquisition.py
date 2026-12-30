"""Stage totals must recover both the original and the reference substitution studies."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_acquisition import ARMS, STAGES, retention, summarize
from .projection_sky import PROFILES, SKIES


def load(name):
    with (Path(__file__).resolve().parents[1]/'docs/metrics'/('projection_'+name+'.csv')).open() as f:
        return [r for r in csv.DictReader(f) if r['clock'] == 'shared']


class Acquisition(unittest.TestCase):
    def test_partition(self):
        mask = np.full((5, 2, 1, 3), 15, 'u1')
        code = np.ones((5, 5, 2, 1, 3), 'u1')
        mask[1:, 0] = 0
        code[1:, :, 0] = 0
        mask[2:, 1, 0] = [3, 1, 15]
        code[2:, :, 1, 0, 1] = 0
        code[0, 2, 0] = 2
        code[:, 2, 1, 0, 0] = 2
        code[:2, 2, 1, 0, 1] = 2
        code[2:, 0, 1, 0, 0] = 2
        code[3:, 2, 1, 0, 2] = 2
        g = np.arange(2)
        def run():
            return [r for r in summarize('test', 'test', mask, code, g, g)
                    if r['axis'] == 'along' and r['shift_m'] == 25]
        a, b, c, d, e = run()
        self.assertEqual([x['event'] for x in (a, b, c, d, e)], [5, 2, 0, 1, 1])
        self.assertEqual(b['coverage_retained_pct'], 50.)
        self.assertEqual(b['event_retained_pct'], 40.)
        self.assertEqual(c['packet_loss'], 1)
        self.assertEqual(c['lost_event'], 1)
        self.assertEqual(d['same_gain'], 1)
        self.assertEqual(e['retained'], 0)
        self.assertEqual(e['added'], 1)
        self.assertIsNone(retention(g > 2, g == 0))
        mask[2, 0] = 1
        with self.assertRaises(ValueError):
            run()

    def test_public(self):
        def key(r):
            return r['profile'], r['axis'], int(r['shift_m'])
        raw = load('acquisition')
        cells = {(*key(r), r['sky'], r['stage']): r for r in raw}
        self.assertEqual(len(raw), len(cells))
        self.assertEqual(len(raw), len(PROFILES)*len(SKIES)*len(ARMS)*len(STAGES))
        measured = {(*key(r), r['sky']): r for r in load('sky')}
        anchors = {key(r): r for r in load('anchors') if r['subset'] == 'all'}
        for axis, m in ARMS:
            template = None
            for profile in PROFILES:
                pref = profile, axis, m
                ideal = 0
                for sky in SKIES:
                    rows = [cells[*pref, sky, stage] for stage in STAGES]
                    a, b, c, d, e = rows
                    if template is None:
                        template = a
                    for name in ('usable', 'control', 'event', 'raw'):
                        self.assertEqual(a[name], template[name])
                        self.assertEqual(e[name], measured[*pref, sky]['warnings' if name == 'raw' else name])
                    self.assertEqual(int(b['gained']), 0)
                    self.assertEqual(c['usable'], d['usable'])
                    self.assertEqual(d['usable'], e['usable'])
                    previous = a
                    for r in rows:
                        def n(name):
                            return int(r[name])
                        self.assertEqual(n('previous'), int(previous['event']))
                        self.assertEqual(n('event')-n('previous'), n('gained')-n('lost'))
                        self.assertEqual(n('packet_gain')+n('same_gain'), n('gained'))
                        self.assertEqual(n('packet_loss')+n('same_loss')+n('lost_event'), n('lost'))
                        self.assertEqual(n('event'), n('retained')+n('added'))
                        self.assertEqual(n('usable')+n('lost_support'), int(previous['usable']))
                        self.assertLessEqual(n('retained'), n('planned'))
                        previous = r
                    ideal += int(d['event'])
                self.assertEqual(ideal, int(anchors[pref]['reference_new' if m else 'reference']))
